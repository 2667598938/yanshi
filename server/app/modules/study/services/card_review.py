"""逐空证据按本人和卡片版本保存。调度统一使用 repetition，提前练习不消费实例。"""

import json
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, tuple_

from app.errors import ApiError
from app.infra.services.transient import digest
from app.models.v3 import ClozeAttempt, ClozeCard, ClozeCycle, ClozeVersion
from app.modules.study.services import cloze, repetition
from app.serializers import iso


class Stamp(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    created_at: str = Field(min_length=1, max_length=64)
    version: int = Field(ge=1, le=2147483647)


class PolicySelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["fixed", "graded", "custom"]
    version: int = Field(ge=1)
    minutes: list[int] = Field(min_length=1, max_length=8)


class Enrollment(Stamp):
    completed_cycle: int | None = Field(default=None, ge=1, le=2147483646)
    policy: PolicySelection | None = None
    confirmed: bool
    rule: Literal["all_independent"]


class ScheduleChange(Stamp):
    occurrence: str = Field(pattern=r"^[0-9a-f]{32}$")
    revision: int = Field(ge=0)
    action: Literal["pause", "resume", "defer"]
    due_at: int | None = None


class Part(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=32)
    answer: str = Field(max_length=1000)
    grade: Literal["remembered", "again", "skipped"]
    aid: Literal["none", "hint", "revealed"]


class PracticeStamp(Stamp):
    # 自由练习和整卡揭示只核对轮次，不占用正式结算的唯一键。
    practice_occurrence: str | None = Field(
        default=None, pattern=r"^(?:[0-9a-f]{32}|completed-[1-9][0-9]{0,9})$"
    )


class VisibleCard(PracticeStamp):
    id: int = Field(ge=1, le=2147483647)


class Reveal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    cards: list[VisibleCard] = Field(min_length=1, max_length=200)


class Aid(Stamp):
    if_due: bool = False
    occurrence: str | None = Field(pattern=r"^[0-9a-f]{32}$")
    id: str = Field(min_length=1, max_length=32)
    aid: Literal["hint", "revealed"]


class Submission(PracticeStamp):
    command_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{12,64}$")
    mode: Literal["practice", "scheduled"]
    occurrence: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    parts: list[Part] = Field(min_length=1, max_length=30)


def parts(data):
    if not data["blanks"]:
        return [{"id": "answer", "answer": data["answer"]}]
    return [
        {"id": item["id"], "answer": data["source"][item["start"] : item["end"]]}
        for item in data["blanks"]
    ]


def _aid_start(state):
    # 曾经到期的同一轮，即使暂停或延后，仍从首次到期算起。
    # 未到期就延期时，以新排期为准。
    due = repetition.scheduled_ms(state)
    ordinal = len(state.get("history", [])) + 1
    for change in reversed(state.get("scheduleHistory", [])):
        if change["ordinal"] != ordinal or change["action"] == "restart":
            break
        if change["at"] >= change["previousDueAt"]:
            due = change["previousDueAt"]
    return due


def schedule(cycle):
    if not cycle:
        return None
    state = json.loads(cycle.state)
    events = state.get("scheduleHistory", [])
    original = repetition.scheduled_ms(state)
    if events and events[-1]["ordinal"] == len(state.get("history", [])) + 1:
        original = events[-1]["originalDueAt"]
    return dict(
        occurrence=cycle.occurrence,
        revision=len(events),
        paused=bool(state.get("reviewPaused")),
        scheduled_at=repetition.scheduled_ms(state),
        original_due_at=original,
        aids_from=_aid_start(state),
        due_at=repetition.due_ms(state),
        stage=state["stage"],
        complete=bool(state["mastered"]),
        rule="all_independent",
        policy=state["reviewPolicy"],
    )


def _preset(kind):
    return {"version": 1, "kind": kind, "minutes": repetition.policy_minutes(kind)}


def state(db, card):
    current = cloze.current(db, card)
    version = current.version if current else 1
    data = cloze.read(db, card, version)
    last = db.scalar(
        select(ClozeAttempt)
        .where(
            ClozeAttempt.user_id == card.user_id,
            ClozeAttempt.card_id == card.id,
            ClozeAttempt.version == version,
        )
        .order_by(ClozeAttempt.id.desc())
        .limit(1)
    )
    cycle = db.get(ClozeCycle, (card.id, version))
    return dict(
        presets={kind: _preset(kind) for kind in ("fixed", "graded")},
        occurrence_aids=json.loads(cycle.state).get("aids", {}) if cycle else {},
        version=version,
        created_at=iso(card.created_at),
        parts=parts(data),
        schedule=schedule(cycle),
        server_time=repetition.now_ms(),
        last=json.loads(last.receipt) if last else None,
    )


def require_version(db, card, body):
    current = cloze.current(db, card)
    if iso(card.created_at) != body.created_at or body.version != (
        current.version if current else 1
    ):
        raise ApiError(409, 40902, "卡片已变化，请重新加载本版")
    if not current:
        cloze.snapshot(db, card, 1)
        db.flush()


def enroll(db, card, body):
    if not body.confirmed or (body.completed_cycle is not None and body.policy is None):
        raise ApiError(400, 40004, "请确认加入复习的版本和推进规则")
    require_version(db, card, body)
    cycle = db.get(ClozeCycle, (card.id, body.version))
    # 旧端省略选择表示原固定八轮。新端发送确认时的完整间隔，防止另一端先加入不同策略。
    policy = body.policy.model_dump() if body.policy else _preset("fixed")
    if policy["version"] != 1:
        raise ApiError(409, 40902, "复习策略版本已变化，请重新核对")
    if policy["kind"] == "custom":
        repetition.policy_minutes("custom", policy["minutes"])
    elif policy != _preset(policy["kind"]):
        raise ApiError(409, 40902, "复习间隔已变化，请重新核对")
    policy["cycle"] = (body.completed_cycle or 0) + 1
    if cycle is not None:
        saved = json.loads(cycle.state)
        previous = saved["reviewPolicy"]
        # 同一周期、同一策略的重复确认只返回当前排期，哪怕该周期也已结束。
        if previous == policy:
            return schedule(cycle)
        if (
            body.completed_cycle != previous["cycle"]
            or cycle.occurrence is not None
            or not saved["mastered"]
        ):
            raise ApiError(409, 40902, "本版已有其他复习安排，请回查")
        custom = policy["minutes"] if policy["kind"] == "custom" else None
        renewed = repetition.restart(saved, policy["kind"], custom, repetition.now_ms())
        renewed.pop("aids", None)
        cycle.occurrence = uuid4().hex
        cycle.state = json.dumps(renewed)
    else:
        if body.completed_cycle is not None:
            raise ApiError(409, 40902, "未找到本版已完成的周期，请回查")
        seed = {
            "stage": 0,
            "mastered": 0,
            "nextReviewAt": repetition.now_ms() + policy["minutes"][0] * 60000,
            "reviewPolicy": policy,
        }
        cycle = ClozeCycle(
            card_id=card.id, version=body.version, occurrence=uuid4().hex, state=json.dumps(seed)
        )
        db.add(cycle)
    return schedule(cycle)


def reschedule(db, card, body):
    require_version(db, card, body)
    cycle = db.get(ClozeCycle, (card.id, body.version))
    if not cycle or cycle.occurrence != body.occurrence:
        raise ApiError(409, 40902, "复习轮次已变化，请回查")
    saved = json.loads(cycle.state)
    events = saved.get("scheduleHistory", [])
    now = repetition.now_ms()
    if body.revision == len(events):
        # 保留原实例、策略与本轮辅助证据。调度调整本身不生成作答。
        updated = repetition.reschedule(saved, body.action, body.due_at, now)
        updated["scheduleHistory"][-1]["occurrence"] = cycle.occurrence
        cycle.state = json.dumps(updated)
    elif not (
        body.revision == len(events) - 1
        and events[-1].get("occurrence") == body.occurrence
        and events[-1]["action"] == body.action
        and body.due_at == (events[-1]["dueAt"] if body.action == "defer" else None)
    ):
        raise ApiError(409, 40902, "复习安排已变化，请回查")
    return {"schedule": schedule(cycle), "server_time": now}


def _remember_aid(state, key, aid):
    if aid != "none":
        aids = state.setdefault("aids", {})
        if aids.get(key) != "revealed":
            aids[key] = aid


def practice_stamp(occurrence, cycle):
    # 不同周期完成时均无下一个正式实例，使用已结束的周期编号区分自由练习。
    return occurrence or (f"completed-{cycle}" if cycle else None)


def _check_practice(stamp, occurrence, state):
    cycle = state["reviewPolicy"]["cycle"] if state else None
    # 旧端没有轮次字段，仍兼容首周期。重开后必须核对，防止迟到的旧揭示污染新周期。
    if "practice_occurrence" in stamp.model_fields_set:
        if stamp.practice_occurrence == practice_stamp(occurrence, cycle):
            return
    elif cycle in (None, 1):
        return
    raise ApiError(409, 40902, "复习轮次已变化，请刷新后重试")


def reveal_cards(db, uid, body):
    """显示整卡或查看当前版本。锁内核对整个选择，只标记本轮曾到期的当前版本。"""
    ids = [row.id for row in body.cards]
    if len(set(ids)) != len(ids):
        raise ApiError(400, 40004, "卡片不能重复")
    owned = {
        card.id: card
        for card in db.scalars(
            select(ClozeCard).where(ClozeCard.user_id == uid, ClozeCard.id.in_(ids))
        )
    }
    if len(owned) != len(ids):
        raise ApiError(404, 40401, "未找到本人卡片")
    versions = cloze.versions(db, owned.values())
    for stamp in body.cards:
        if stamp.version != versions.get(stamp.id, 1) or stamp.created_at != iso(
            owned[stamp.id].created_at
        ):
            raise ApiError(409, 40902, "卡片版本已变化，请刷新列表")
    # 一次合读每张卡的当前周期，避免逐卡查库和误写历史版本。
    pairs = [(cid, versions.get(cid, 1)) for cid in ids]
    stamps = {stamp.id: stamp for stamp in body.cards}
    cycles = db.execute(
        select(ClozeCycle, ClozeVersion.payload)
        .join(
            ClozeVersion,
            (ClozeVersion.card_id == ClozeCycle.card_id)
            & (ClozeVersion.version == ClozeCycle.version),
        )
        .where(
            tuple_(ClozeCycle.card_id, ClozeCycle.version).in_(pairs),
        )
    )
    now = repetition.now_ms()
    for cycle, payload in cycles:
        state = json.loads(cycle.state)
        _check_practice(stamps.pop(cycle.card_id), cycle.occurrence, state)
        if not cycle.occurrence:
            continue
        due = _aid_start(state)
        if due is not None and due <= now:
            for part in parts(json.loads(payload)):
                _remember_aid(state, part["id"], "revealed")
            cycle.state = json.dumps(state)
    for stamp in stamps.values():
        _check_practice(stamp, None, {})
    return {"confirmed": ids}


def record_aid(db, card, body):
    require_version(db, card, body)
    cycle = db.get(ClozeCycle, (card.id, body.version))
    occurrence = cycle.occurrence if cycle else None
    if body.occurrence != occurrence or (not body.if_due and not occurrence):
        raise ApiError(409, 40902, "复习轮次已变化，请回查")
    if body.id not in {part["id"] for part in parts(cloze.read(db, card, body.version))}:
        raise ApiError(409, 40902, "空位已变化，请回查")
    state = json.loads(cycle.state) if cycle else {}
    now = repetition.now_ms()
    due = _aid_start(state)
    if occurrence and due is not None and due <= now:
        _remember_aid(state, body.id, body.aid)
        cycle.state = json.dumps(state)
    elif not body.if_due:
        raise ApiError(409, 40902, "本轮尚未到期，请回查")
    return {"occurrence": occurrence, "aids": state.get("aids", {}), "server_time": now}


def submit(db, card, body):
    # 未发送新字段时生成与升级前相同的签名，保留已有命令回放能力。
    exclude = set() if "practice_occurrence" in body.model_fields_set else {"practice_occurrence"}
    signature = digest(f"{card.id}:" + body.model_dump_json(exclude=exclude))
    old = db.scalar(
        select(ClozeAttempt).where(
            ClozeAttempt.user_id == card.user_id, ClozeAttempt.command_id == body.command_id
        )
    )
    if old:
        if old.signature != signature:
            raise ApiError(409, 40903, "本次提交编号已用于其他内容")
        return json.loads(old.receipt)
    require_version(db, card, body)
    expected = parts(cloze.read(db, card, body.version))
    if [p.id for p in body.parts] != [p["id"] for p in expected]:
        raise ApiError(400, 40004, "请按原顺序提交每一个空位，不能遗漏或重复")
    for p in body.parts:
        if "\x00" in p.answer or (p.grade == "skipped") != (not p.answer.strip()):
            raise ApiError(400, 40004, "请填写作答内容，或留空并选择跳过")
    if (body.mode == "scheduled") != (body.occurrence is not None):
        raise ApiError(400, 40004, "正式复习须绑定实例，自由练习不能结算实例")
    now = repetition.now_ms()
    cycle = db.get(ClozeCycle, (card.id, body.version))
    previous = json.loads(cycle.state) if cycle else {}
    due = repetition.due_ms(previous)
    formal = body.mode == "scheduled"
    if not formal:
        _check_practice(body, cycle.occurrence if cycle else None, previous)
    else:
        if "practice_occurrence" in body.model_fields_set:
            raise ApiError(400, 40004, "到期复习不能指定自由练习轮次")
        if not cycle or body.occurrence != cycle.occurrence:
            raise ApiError(409, 40902, "复习轮次已变化，请回查")
        if due is None or due > now:
            raise ApiError(409, 40902, "尚未到期，可先做自由练习")
    # 本轮到期后的提示不能因刷新、换端、重复练习或客户端改报而消失。
    # 签名仍按原请求计算，回执只写入本次结算实际采用的证据。
    result = body.model_dump(exclude=exclude)
    started = _aid_start(previous)
    if cycle and cycle.occurrence and started is not None and started <= now:
        for part in result["parts"]:
            _remember_aid(previous, part["id"], part["aid"])
            if formal:
                part["aid"] = previous.get("aids", {}).get(part["id"], "none")
        if not formal:
            cycle.state = json.dumps(previous)
    independent = sum(
        part["grade"] == "remembered" and part["aid"] == "none" for part in result["parts"]
    )
    advanced = formal and independent == len(expected)
    if formal:
        previous.pop("aids", None)
        next_state = repetition.advance(previous, advanced, now)
        cycle.state = json.dumps(next_state)
        cycle.occurrence = None if next_state["mastered"] else uuid4().hex
    result.update(
        at=now,
        independent=independent,
        advanced=advanced,
        schedule=schedule(cycle),
    )
    db.add(
        ClozeAttempt(
            user_id=card.user_id,
            card_id=card.id,
            version=body.version,
            command_id=body.command_id,
            occurrence=body.occurrence,
            signature=signature,
            receipt=json.dumps(result, ensure_ascii=False),
        )
    )
    return result
