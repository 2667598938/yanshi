"""逐空证据按本人和卡片版本保存。调度统一使用 repetition，提前练习不消费实例。"""

import json
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.errors import ApiError
from app.infra.services.transient import digest
from app.models.v3 import ClozeAttempt, ClozeCycle
from app.modules.study.services import cloze, repetition
from app.serializers import iso


class Stamp(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    created_at: str = Field(min_length=1, max_length=64)
    version: int = Field(ge=1, le=2147483647)


class Enrollment(Stamp):
    confirmed: bool
    rule: Literal["all_independent"]


class Part(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=32)
    answer: str = Field(max_length=1000)
    grade: Literal["remembered", "again", "skipped"]
    aid: Literal["none", "hint", "revealed"]


class Submission(Stamp):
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


def schedule(cycle):
    if not cycle:
        return None
    state = json.loads(cycle.state)
    return dict(
        occurrence=cycle.occurrence,
        due_at=repetition.due_ms(state),
        stage=state["stage"],
        complete=bool(state["mastered"]),
        rule="all_independent",
        policy=state["reviewPolicy"],
    )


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
    return dict(
        version=version,
        created_at=iso(card.created_at),
        parts=parts(data),
        schedule=schedule(db.get(ClozeCycle, (card.id, version))),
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
    if not body.confirmed:
        raise ApiError(400, 40004, "请确认加入复习的版本和推进规则")
    require_version(db, card, body)
    cycle = db.get(ClozeCycle, (card.id, body.version))
    if cycle is None:
        minutes = list(repetition.INTERVALS)
        seed = {
            "stage": 0,
            "mastered": 0,
            "nextReviewAt": repetition.now_ms() + minutes[0] * 60000,
            "reviewPolicy": {"kind": "fixed", "minutes": minutes, "cycle": 1, "version": 1},
        }
        cycle = ClozeCycle(
            card_id=card.id, version=body.version, occurrence=uuid4().hex, state=json.dumps(seed)
        )
        db.add(cycle)
    return schedule(cycle)


def submit(db, card, body):
    signature = digest(f"{card.id}:" + body.model_dump_json())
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
    independent = sum(p.grade == "remembered" and p.aid == "none" for p in body.parts)
    now = repetition.now_ms()
    cycle = db.get(ClozeCycle, (card.id, body.version))
    advanced = False
    if body.mode == "scheduled":
        if not cycle or body.occurrence != cycle.occurrence:
            raise ApiError(409, 40902, "复习轮次已变化，请回查")
        previous = json.loads(cycle.state)
        due = repetition.due_ms(previous)
        if due is None or due > now:
            raise ApiError(409, 40902, "尚未到期，可先做自由练习")
        advanced = independent == len(expected)
        next_state = repetition.advance(previous, advanced, now)
        cycle.state = json.dumps(next_state)
        cycle.occurrence = None if next_state["mastered"] else uuid4().hex
    result = dict(
        **body.model_dump(),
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
