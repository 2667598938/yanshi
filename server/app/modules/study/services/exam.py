"""严格纸笔考试。到期即以截止前已确认的文本为准，读写时物化封存状态。"""

import json
from datetime import UTC, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.errors import ApiError
from app.infra.services.transient import digest
from app.models.ai import AIWalletRun
from app.models.session import StrictExam, TimerLease
from app.time import utcnow

KEY = r"^[a-zA-Z0-9_-]{12,64}$"


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    attempt_id: str = Field(pattern=KEY)
    year: int = Field(ge=1900, le=2100)
    subject: str = Field(min_length=1, max_length=100)
    confirmed: bool


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=1)
    command_id: str = Field(pattern=KEY)
    action: Literal["save", "submit", "takeover"]
    answer: str | None = Field(default=None, max_length=10000)


def latest(db, uid):
    return db.scalar(
        select(StrictExam)
        .where(StrictExam.user_id == uid)
        .order_by(
            StrictExam.sealed_at.is_(None).desc(),
            StrictExam.started_at.desc(),
            StrictExam.attempt_id.desc(),
        )
        .limit(1)
        .execution_options(populate_existing=True)
    )


def reject_during_exam(db, uid):
    if db.scalar(
        select(StrictExam.attempt_id)
        .where(
            StrictExam.user_id == uid,
            StrictExam.sealed_at.is_(None),
            StrictExam.deadline > utcnow(),
        )
        .limit(1)
    ):
        raise ApiError(409, 40948, "严格模考尚未交卷，暂不能回看封卷、启动其他计时或新 AI 请求")


def expire(row, now):
    if row and not row.sealed_at and now >= row.deadline:
        row.sealed_at = row.deadline
        row.revision += 1


def ms(value):
    return int(value.replace(tzinfo=UTC).timestamp() * 1000) if value else None


def view(db, row, sid):
    if row is None:
        return None
    now = utcnow()
    expire(row, now)
    if row.sealed_at:
        # 旧开场和交卷命令的回执也不能绕过下一场的回看限制。
        reject_during_exam(db, row.user_id)
    state = (
        "open" if not row.sealed_at else "expired" if row.sealed_at == row.deadline else "submitted"
    )
    payload = dict(
        mode="strict",
        attempt_id=row.attempt_id,
        year=row.year,
        subject=row.subject,
        started_at=ms(row.started_at),
        deadline=ms(row.deadline),
        server_now=ms(now),
        sealed_at=ms(row.sealed_at),
        state=state,
        answer=row.answer,
        revision=row.revision,
        writable=not row.sealed_at and row.writer == digest(sid),
    )
    db.commit()
    return payload


def start(db, uid, sid, body):
    if not body.confirmed:
        raise ApiError(400, 40004, "请确认规则和连续计时")
    prior = db.get(StrictExam, (uid, body.attempt_id))
    if prior:
        if (prior.year, prior.subject) != (body.year, body.subject):
            raise ApiError(409, 40902, "场次编号已用于其他试卷")
        return view(db, prior, sid)
    last = latest(db, uid)
    lease = db.get(TimerLease, uid)
    now = utcnow()
    expire(last, now)
    if (last and not last.sealed_at) or (lease and lease.expires_at > now):
        raise ApiError(409, 40920, "请先结束当前计时或交卷")
    if db.scalar(
        select(AIWalletRun.id)
        .where(AIWalletRun.user_id == uid, AIWalletRun.state == "reserved")
        .limit(1)
    ):
        raise ApiError(409, 40948, "请先等待进行中的 AI 请求结束")
    row = StrictExam(
        user_id=uid,
        attempt_id=body.attempt_id,
        subject=body.subject,
        year=body.year,
        started_at=now,
        deadline=now + timedelta(minutes=180),
        writer=digest(sid),
        revision=1,
        answer="",
        receipts="{}",
    )
    db.add(row)
    return view(db, row, sid)


def change(db, uid, sid, key, body):
    row = db.get(StrictExam, (uid, key), populate_existing=True)
    if not row:
        raise ApiError(404, 40401, "未找到本人场次")
    receipts = json.loads(row.receipts)
    fingerprint = digest(sid + ":" + body.model_dump_json())
    if body.command_id in receipts:
        if receipts[body.command_id] != fingerprint:
            raise ApiError(409, 40903, "命令编号已使用")
        return view(db, row, sid)
    now = utcnow()
    expire(row, now)
    if row.sealed_at:
        db.commit()
        raise ApiError(409, 40902, "已封卷，请回查最终答题稿")
    if row.revision != body.revision:
        raise ApiError(409, 40902, "场次已更新，先取回服务器版本")
    if body.action == "takeover":
        if body.answer is not None:
            raise ApiError(400, 40004, "接管不能改写答题稿")
        row.writer = digest(sid)
    else:
        if row.writer != digest(sid):
            raise ApiError(409, 40920, "只有主答题设备可以保存或交卷")
        if body.answer is None:
            raise ApiError(400, 40004, "缺少答题稿")
        row.answer = body.answer
        if body.action == "submit":
            row.sealed_at = now
    row.revision += 1
    receipts[body.command_id] = fingerprint
    row.receipts = json.dumps(receipts)
    return view(db, row, sid)


def history(db, uid):
    now = utcnow()
    last = latest(db, uid)
    expire(last, now)
    db.flush()
    reject_during_exam(db, uid)
    table = StrictExam
    records = db.execute(
        select(table.attempt_id, table.year, table.subject, table.deadline, table.sealed_at)
        .where(table.user_id == uid, table.sealed_at.is_not(None))
        .order_by(table.sealed_at.desc(), table.attempt_id.desc())
        .limit(20)
    )
    result = [
        dict(
            attempt_id=key,
            year=year,
            subject=subject,
            sealed_at=ms(sealed),
            state="expired" if sealed == deadline else "submitted",
        )
        for key, year, subject, deadline, sealed in records
    ]
    db.commit()
    return result


def sealed(db, uid, sid, key):
    reject_during_exam(db, uid)
    row = db.get(StrictExam, (uid, key))
    if not row:
        raise ApiError(404, 40401, "未找到本人场次")
    expire(row, utcnow())
    if not row.sealed_at:
        raise ApiError(409, 40902, "场次尚未封卷")
    return view(db, row, sid)
