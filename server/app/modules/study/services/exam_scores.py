"""本人确认封卷的逐题自评。只记录标过题号的题目，不把小计当作整卷成绩。"""

import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from app.errors import ApiError
from app.infra.services.transient import digest
from app.models.session import StrictExam, StrictExamScore
from app.modules.study.services import exam
from app.time import utcnow

HEADING = re.compile(r"^【第([1-9][0-9]{0,2})题】(?:\r?\n|$)", re.MULTILINE)


class Mark(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    number: int = Field(ge=1, le=999)
    earned: int = Field(ge=0, le=100000)
    possible: int = Field(ge=1, le=100000)
    basis: str | None = Field(default=None, min_length=1, max_length=240)

    @field_validator("basis")
    @classmethod
    def personal_basis(cls, value):
        if value is not None and (
            not value.strip() or re.search(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\ufeff]", value)
        ):
            raise ValueError("请填写单行判分依据或留空")
        return value


class SingleChoice(Mark):
    rule: Literal["single_exact_v1"]
    key: str = Field(pattern=r"^[A-Z]$", min_length=1, max_length=1)


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    command_id: str = Field(pattern=exam.KEY)
    revision: int = Field(ge=1)
    sealed_at: int = Field(ge=1)
    previous_version: int = Field(ge=0, le=2147483646)
    rule: Literal["manual_v1", "mixed_v1"]
    confirmed: bool
    items: list[Mark | SingleChoice] = Field(min_length=1, max_length=999)


def _paper(db, uid, key):
    row = db.get(StrictExam, (uid, key))
    if not row:
        raise ApiError(404, 40401, "未找到本人场次")
    exam.reject_during_exam(db, uid)
    exam.expire(row, exam.utcnow())
    if not row.sealed_at:
        raise ApiError(409, 40902, "请先回查封卷")
    return row


def history(db, uid, key, before_version=None):
    _paper(db, uid, key)
    query = select(StrictExamScore.receipt).where(
        StrictExamScore.user_id == uid, StrictExamScore.attempt_id == key
    )
    if before_version is not None:
        query = query.where(StrictExamScore.version < before_version)
    scores = db.scalars(query.order_by(StrictExamScore.version.desc()).limit(20))
    result = [json.loads(record) for record in scores]
    db.commit()
    return result


def _score(answer, body):
    items = body.items
    if sum(len(item.basis or "") for item in items) > 10000:
        raise ApiError(400, 40004, "每版判分依据合计不能超过 10000 字")
    mixed = any(isinstance(item, SingleChoice) for item in items)
    if mixed != (body.rule == "mixed_v1"):
        raise ApiError(400, 40004, "请核对分项评分规则")
    evidence = []
    labels = list(HEADING.finditer(answer))
    numbers = [int(label[1]) for label in labels]
    if len(numbers) != len(set(numbers)) or numbers != [item.number for item in items]:
        raise ApiError(400, 40004, "请逐题核对封卷题号，避免重复、遗漏或改序")
    for i, item in enumerate(items):
        stop = labels[i + 1].start() if i + 1 < len(labels) else len(answer)
        text = answer[labels[i].end() : stop].strip()
        mark = item.model_dump(exclude_none=True)
        if isinstance(item, SingleChoice):
            # 本人显式选用单选全对计分。仅按原卷的独立字母判定，绝不猜测多选或推导过程。
            if not re.fullmatch("[A-Za-z]", text):
                raise ApiError(400, 40004, "单选题作答须为独立的英文字母，请改用手动自评")
            mark["answer"] = text.upper()
            mark["earned"] = item.possible if mark["answer"] == item.key else 0
            if mark["earned"] != item.earned:
                raise ApiError(400, 40004, "单选题得分与封卷及本人答案键不一致")
        evidence.append(mark)
        if item.earned > item.possible or (not text and item.earned):
            raise ApiError(400, 40004, "自评分不能超过满分，空白作答只能确认零分")
    total = sum(item.possible for item in items)
    if total > 100000:
        raise ApiError(400, 40004, "分项满分之和不能超过 1000 分")
    return evidence, sum(mark["earned"] for mark in evidence), total


def confirm(db, uid, key, body):
    row = _paper(db, uid, key)
    if not body.confirmed:
        raise ApiError(400, 40004, "请确认本人的非官方自评")
    if row.revision != body.revision or exam.ms(row.sealed_at) != body.sealed_at:
        raise ApiError(409, 40902, "封卷已变化，请重新核对")
    # 未填写个人依据时，保持旧版操作的序列化结果，允许升级后按原命令重试。
    signature = digest(key + ":" + body.model_dump_json(exclude_none=True))
    saved = db.scalar(
        select(StrictExamScore).where(
            StrictExamScore.user_id == uid, StrictExamScore.command_id == body.command_id
        )
    )
    if saved:
        if saved.signature != signature:
            raise ApiError(409, 40903, "该操作已用于另一份自评")
        return json.loads(saved.receipt)
    version = (
        db.scalar(
            select(func.max(StrictExamScore.version)).where(
                StrictExamScore.user_id == uid, StrictExamScore.attempt_id == key
            )
        )
        or 0
    )
    if version != body.previous_version:
        raise ApiError(409, 40902, "已有新版自评，请重新核对")
    items, earned, possible = _score(row.answer, body)
    receipt = dict(
        **body.model_dump(exclude={"items"}),
        items=items,
        source="self",
        scale=100,
        attempt_id=key,
        version=version + 1,
        earned=earned,
        possible=possible,
        confirmed_at=exam.ms(utcnow()),
    )
    db.add(
        StrictExamScore(
            user_id=uid,
            attempt_id=key,
            command_id=body.command_id,
            version=version + 1,
            signature=signature,
            receipt=json.dumps(receipt),
        )
    )
    db.commit()
    return receipt
