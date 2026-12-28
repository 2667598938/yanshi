"""本人文本与 PDF 文字层。原文不可改写，选区按 Unicode 码点计，左闭右开。"""

import hashlib
import json
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import delete, func, select
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.upload_form import upload_form
from app.infra.services.write_guard import account_write
from app.models import LearningRecord
from app.models.v3 import Passage, PassageMark, PassagePDF
from app.modules.study.services import pdf_text
from app.modules.study.services.records import record_type

router = APIRouter(prefix="/passages")


class Text(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=50000)

    @field_validator("title", "text")
    @classmethod
    def nonempty(cls, value):
        if not value.strip() or "\x00" in value:
            raise ValueError("请检查标题和正文")
        return value


class Edition(Text):
    expected: int = Field(ge=1)


class Mark(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1, max_length=2000)
    kind: Literal["bookmark", "note", "link"]
    note: str = Field(default="", max_length=1000)
    target: str | None = Field(default=None, min_length=1, max_length=500)


def latest(db, uid, key):
    return db.scalar(
        select(func.max(Passage.version)).where(Passage.user_id == uid, Passage.key == key)
    )


def check(db, uid, key, expected):
    current = latest(db, uid, key)
    if not current:
        raise ApiError(404, 40401, "资料不存在")
    if current != expected:
        raise ApiError(409, 40902, "已有新版本，请重新查看")


def get(db, uid, key, version):
    row = db.get(Passage, (uid, key, version))
    if not row:
        raise ApiError(404, 40401, "资料版本不存在")
    return row


def write(db, uid, key, version, body):
    db.add(
        Passage(user_id=uid, key=key, version=version, title=body.title.strip(), content=body.text)
    )
    db.commit()
    return ok(dict(key=key, version=version))


@router.get("")
def entries(user=Depends(get_current_user), db=Depends(get_db)):
    versions = (
        select(Passage.key, func.max(Passage.version).label("version"))
        .where(Passage.user_id == user.id)
        .group_by(Passage.key)
        .subquery()
    )
    return ok(
        [
            dict(key=k, version=v, title=t)
            for k, v, t in db.execute(
                select(Passage.key, Passage.version, Passage.title)
                .where(
                    Passage.user_id == user.id,
                    Passage.key == versions.c.key,
                    Passage.version == versions.c.version,
                )
                .order_by(Passage.title, Passage.key)
            )
        ]
    )


@router.get("/targets")
def targets(user=Depends(get_current_user), db=Depends(get_db)):
    rows = db.execute(
        select(LearningRecord.id, LearningRecord.body)
        .where(
            LearningRecord.user_id == user.id,
            LearningRecord.deleted == 0,
            record_type(db).in_(("task", "mistake")),
        )
        .order_by(LearningRecord.updated_at.desc(), LearningRecord.id)
        .limit(100)
    )
    result = []
    for rid, body in rows:
        record = json.loads(body)
        key = "title" if record["type"] == "task" else "content"
        result.append(
            dict(id=rid, type=record["type"], label=str(record.get(key) or "无文字标题")[:64])
        )
    return ok(result)


class PDFSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00]+$")
    key: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    expected: int | None = Field(default=None, ge=1, le=2147483646)


def _save_pdf(db, request, uid, selection, data):
    source = pdf_text.extract(data)
    with account_write(db, uid):
        # 解析可能耗时。没有持锁等待解析，写入前按最新账号、会话和版本再核对。
        db.expire_all()
        if get_current_user(request, db).id != uid:
            raise ApiError(401, 40101, "请重新登录")
        if selection.key:
            check(db, uid, selection.key, selection.expected)
        key = selection.key or uuid4().hex
        version = (selection.expected or 0) + 1
        ref = dict(user_id=uid, key=key, version=version)
        db.add(Passage(**ref, title=selection.title, content=source["text"]))
        db.flush()
        db.add(
            PassagePDF(
                **ref,
                source_hash=hashlib.sha256(data).hexdigest(),
                pages=json.dumps(source["pages"]),
            )
        )
        db.commit()
        return ok(dict(key=key, version=version))


@router.post("/pdf/import")
async def import_pdf(
    request: Request, response: Response, user=Depends(get_current_user), db=Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    uid = user.id
    db.rollback()
    request.app.state.transient.limit(f"passage-pdf:{uid}", 8, 60)
    form = await upload_form(request, pdf_text.MAX_BYTES, 1)
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile) or not isinstance(form.get("selection"), str):
            raise ApiError(400, 40001, "请上传 PDF 并填写标题")
        try:
            selection = PDFSelection.model_validate_json(form["selection"])
        except ValidationError:
            raise ApiError(400, 40001, "请检查标题与资料版本") from None
        if bool(selection.key) != bool(selection.expected):
            raise ApiError(400, 40001, "请同时指定资料和原版本")
        data = await file.read(pdf_text.MAX_BYTES + 1)
    finally:
        await form.close()
    return await run_in_threadpool(_save_pdf, db, request, uid, selection, data)


@router.post("")
def create(body: Text, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        return write(db, user.id, uuid4().hex, 1, body)


@router.post("/{key}")
def replace(key: str, body: Edition, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        check(db, user.id, key, body.expected)
        return write(db, user.id, key, body.expected + 1, body)


@router.delete("/{key}")
def remove(
    key: str, expected: int = Query(ge=1), user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        check(db, user.id, key, expected)
        db.execute(
            delete(PassageMark).where(PassageMark.user_id == user.id, PassageMark.key == key)
        )
        db.execute(delete(Passage).where(Passage.user_id == user.id, Passage.key == key))
        db.commit()
        return ok()


@router.get("/{key}/{version}")
def read(
    key: str, version: int, response: Response, user=Depends(get_current_user), db=Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    row = get(db, user.id, key, version)
    source = db.get(PassagePDF, (user.id, key, version))
    pdf = {"sha256": source.source_hash, "pages": json.loads(source.pages)} if source else None
    if pdf:
        # 保持原接口的 pages 结构。旧版没有行框时仍可按页回跳。
        layouts = {str(p["page"]): p.pop("layout") for p in pdf["pages"] if "layout" in p}
        if layouts:
            pdf["layouts"] = layouts
    marks = db.scalars(
        select(PassageMark).where(
            PassageMark.user_id == user.id, PassageMark.key == key, PassageMark.version == version
        )
    )
    saved = []
    for mark in marks:
        item = dict(id=mark.id, **json.loads(mark.payload))
        if pdf:
            item["pages"] = [
                p["page"]
                for p in pdf["pages"]
                if max(p["start"], item["start"]) < min(p["end"], item["end"])
            ]
        saved.append(item)
    return ok(
        dict(
            key=key,
            title=row.title,
            text=row.content,
            version=version,
            latest=latest(db, user.id, key),
            marks=saved,
            **({"pdf": pdf} if pdf else {}),
        )
    )


@router.post("/{key}/{version}/marks")
def add_mark(
    key: str, version: int, body: Mark, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        row = get(db, user.id, key, version)
        if (
            body.end > len(row.content)
            or not body.quote.strip()
            or row.content[body.start : body.end] != body.quote
        ):
            raise ApiError(400, 40004, "选区与原文不符，请重新选取")
        if (body.kind == "note" and not body.note.strip()) or (body.kind == "link") != bool(
            body.target
        ):
            raise ApiError(400, 40004, "请检查标注内容")
        if body.target:
            item = db.get(LearningRecord, (user.id, body.target))
            if (
                not item
                or item.deleted
                or json.loads(item.body).get("type") not in {"task", "mistake"}
            ):
                raise ApiError(404, 40401, "未找到本人的任务或错题")
        mid = uuid4().hex
        db.add(
            PassageMark(
                user_id=user.id, id=mid, key=key, version=version, payload=body.model_dump_json()
            )
        )
        db.commit()
        return ok(dict(id=mid))


@router.delete("/{key}/{version}/marks/{mid}")
def remove_mark(
    key: str, version: int, mid: str, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        row = db.get(PassageMark, (user.id, mid))
        if not row or row.key != key or row.version != version:
            raise ApiError(404, 40401, "标注不存在")
        db.delete(row)
        db.commit()
        return ok()


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1, max_length=2000)


class CopyMark(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    target_version: int = Field(ge=1)
    selection: Selection | None = None
    start: int = Field(ge=0)
    confirmed: bool


@router.post("/{key}/{version}/marks/{mid}/copy")
def copy_mark(
    key: str,
    version: int,
    mid: str,
    body: CopyMark,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    with account_write(db, user.id):
        uid = user.id
        target = body.target_version
        check(db, uid, key, target)
        source = db.get(PassageMark, (uid, mid))
        if not source or source.key != key or source.version != version:
            raise ApiError(404, 40401, "标注不存在")
        mark = Mark.model_validate_json(source.payload)
        original = get(db, uid, key, version).content
        text = get(db, uid, key, target).content
        chosen = body.selection
        if chosen is not None:
            matched = (
                chosen.start == body.start
                and chosen.end == body.start + len(mark.quote)
                and chosen.quote == mark.quote == text[chosen.start : chosen.end]
            )
        else:
            matched = text.find(mark.quote) == body.start == text.rfind(mark.quote)
        if (
            not body.confirmed
            or version >= target
            or mark.kind == "link"
            or mark.target
            or original[mark.start : mark.end] != mark.quote
            or not matched
        ):
            raise ApiError(409, 40902, "请在新版核对选区后确认复制，关联需重新选择")
        mark.start = body.start
        mark.end = body.start + len(mark.quote)
        payload = mark.model_dump_json()
        existing = db.scalar(
            select(PassageMark.id)
            .where(
                PassageMark.user_id == uid,
                PassageMark.key == key,
                PassageMark.version == target,
                PassageMark.payload == payload,
            )
            .order_by(PassageMark.id)
            .limit(1)
        )
        if existing:
            return ok(dict(id=existing))
        new_id = uuid4().hex
        db.add(PassageMark(user_id=uid, id=new_id, key=key, version=target, payload=payload))
        db.commit()
        return ok(dict(id=new_id))
