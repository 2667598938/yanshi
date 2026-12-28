"""保存问答卡和挖空卡版本。旧卡无可靠原文时不推断空位。"""

import json
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.errors import ApiError
from app.models.v3 import ClozeCard, ClozeVersion
from app.serializers import iso
from app.time import utcnow


class Span(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class Blanks(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: str = Field(min_length=1, max_length=5000)
    subject: str | None = Field(default=None, max_length=100)
    blanks: list[Span] = Field(min_length=1, max_length=30)


class Revision(Blanks):
    expected: int = Field(ge=1)


def payload(row, version=1):
    return dict(
        id=row.id,
        front=row.front,
        answer=row.answer,
        subject=row.subject,
        created_at=iso(row.created_at),
        updated_at=iso(row.updated_at),
        version=version,
    )


def versions(db, rows):
    return dict(
        db.execute(
            select(ClozeVersion.card_id, func.max(ClozeVersion.version))
            .where(ClozeVersion.card_id.in_([r.id for r in rows]))
            .group_by(ClozeVersion.card_id)
        ).all()
    )


def current(db, row):
    return db.scalar(
        select(ClozeVersion)
        .where(ClozeVersion.card_id == row.id)
        .order_by(ClozeVersion.version.desc())
        .limit(1)
    )


def snapshot(db, row, version, source=None, spans=None):
    item = payload(row, version)
    data = {**item, "source": source, "blanks": spans or []}
    db.add(
        ClozeVersion(card_id=row.id, version=version, payload=json.dumps(data, ensure_ascii=False))
    )
    return item


def read(db, row, version):
    history = db.get(ClozeVersion, (row.id, version))
    if history:
        return json.loads(history.payload)
    if version == 1 and not current(db, row):
        return {**payload(row), "source": None, "blanks": []}
    raise ApiError(404, 40401, "卡片版本不存在")


def revise_legacy(db, row, body):
    last = current(db, row)
    if last and json.loads(last.payload)["blanks"]:
        raise ApiError(409, 40902, "请使用保留原文和空位的编辑方式")
    if not last:
        snapshot(db, row, 1)
    row.front, row.answer, row.subject = body.front, body.answer, body.subject
    row.updated_at = utcnow()
    return snapshot(db, row, last.version + 1 if last else 2)


def compose(db, uid, body, row=None):
    version = 1
    stable = {}
    if row:
        prev = current(db, row)
        if not prev or prev.version != body.expected:
            raise ApiError(409, 40902, "卡片已变化，请先查看最新版本")
        old = json.loads(prev.payload)
        for blank in old["blanks"]:
            a, b = blank["start"], blank["end"]
            stable[a, b, old["source"][a:b]] = blank["id"]
        version = prev.version + 1
    else:
        row = ClozeCard(user_id=uid)
        db.add(row)
    offset = 0
    answers, parts, blanks = [], [], []
    for index, span in enumerate(body.blanks, 1):
        a, b = span.start, span.end
        text = body.source[a:b]
        if a < offset or b > len(body.source) or not text.strip() or "\x00" in body.source:
            raise ApiError(400, 40004, "空位须按顺序选择、有原文且不能重叠")
        answers.append(text)
        parts.extend([body.source[offset:a], f"〔{index}〕"])
        blanks.append(dict(start=a, end=b, id=stable.get((a, b, text)) or uuid4().hex))
        offset = b
    row.front = "".join(parts) + body.source[offset:]
    row.answer = " / ".join(answers)
    row.subject = body.subject
    if len(row.answer) > 500 or len(row.front) > 5000:
        raise ApiError(400, 40004, "挖空后题面不能超过 5000 字，答案合计不能超过 500 字")
    row.updated_at = utcnow()
    db.flush()
    return snapshot(db, row, version, body.source, blanks)
