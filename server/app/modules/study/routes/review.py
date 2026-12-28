import json
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import JSON, Numeric, case, cast, delete, func, select, tuple_

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.models import LearningRecord
from app.models.v3 import (
    ClozeCard,
    ClozeCycle,
    ClozeVersion,
    PaperScore,
)
from app.modules.study.routes.study_records import _owned
from app.modules.study.services import card_review, cloze, repetition
from app.modules.study.services.assessment import assessment, mock_minutes
from app.modules.study.services.records import record_type
from app.modules.sync.services.sync import execute_commands
from app.serializers import iso

router = APIRouter()


# ---------------------------------------------------------------- 挖空背诵


class ClozeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: str = Field(min_length=1, max_length=5000)
    answer: str = Field(min_length=1, max_length=500)
    subject: str | None = Field(default=None, max_length=100)


@router.post("/cloze-cards/reveal")
def reveal_cards(body: card_review.Reveal, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        result = card_review.reveal_cards(db, user.id, body)
        db.commit()
        return ok(result)


@router.post("/cloze-cards/blanks")
def create_blanks(body: cloze.Blanks, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        item = cloze.compose(db, user.id, body)
        db.commit()
        return ok(item)


@router.put("/cloze-cards/{card_id}/blanks")
def change_blanks(
    card_id: int, body: cloze.Revision, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        row = _owned(db, ClozeCard, card_id, user.id)
        item = cloze.compose(db, user.id, body, row)
        db.commit()
        return ok(item)


@router.get("/cloze-cards/{card_id}/versions/{version}")
def card_version(card_id: int, version: int, user=Depends(get_current_user), db=Depends(get_db)):
    return ok(cloze.read(db, _owned(db, ClozeCard, card_id, user.id), version))


@router.get("/cloze-cards")
def list_cloze(subject: str | None = None, user=Depends(get_current_user), db=Depends(get_db)):
    query = select(ClozeCard).where(ClozeCard.user_id == user.id)
    if subject:
        query = query.where(ClozeCard.subject == subject)
    rows = db.scalars(query.order_by(ClozeCard.id.desc()).limit(200)).all()
    versions = cloze.versions(db, rows)
    # 只取当前版本的轮次标识，不读取整段复习历史。
    pairs = [(r.id, versions.get(r.id, 1)) for r in rows]
    cycle = (
        cast(ClozeCycle.state, JSON)["reviewPolicy"]["cycle"].as_integer()
        if db.get_bind().dialect.name == "postgresql"
        else func.json_extract(ClozeCycle.state, "$.reviewPolicy.cycle")
    )
    occurrences = {
        cid: card_review.practice_stamp(occurrence, completed)
        for cid, occurrence, completed in db.execute(
            select(
                ClozeCycle.card_id,
                ClozeCycle.occurrence,
                case((ClozeCycle.occurrence.is_(None), cycle)),
            ).where(tuple_(ClozeCycle.card_id, ClozeCycle.version).in_(pairs))
        )
    }
    return ok(
        [
            cloze.payload(r, versions.get(r.id, 1)) | {"practice_occurrence": occurrences.get(r.id)}
            for r in rows
        ]
    )


@router.post("/cloze-cards")
def create_cloze(body: ClozeInput, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = ClozeCard(user_id=user.id, front=body.front, answer=body.answer, subject=body.subject)
        db.add(row)
        db.commit()
        db.refresh(row)
        return ok(cloze.payload(row))


@router.get("/cloze-cards/{card_id}")
def get_cloze(card_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    row = _owned(db, ClozeCard, card_id, user.id)
    return ok(cloze.payload(row, cloze.versions(db, [row]).get(row.id, 1)))


@router.put("/cloze-cards/{card_id}")
def update_cloze(
    card_id: int, body: ClozeInput, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        row = _owned(db, ClozeCard, card_id, user.id)
        result = cloze.revise_legacy(db, row, body)
        db.commit()
        return ok(result)


@router.delete("/cloze-cards/{card_id}")
def delete_cloze(card_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = _owned(db, ClozeCard, card_id, user.id)
        db.execute(delete(ClozeVersion).where(ClozeVersion.card_id == card_id))
        db.delete(row)
        db.commit()
        return ok()


# ---------------------------------------------------------------- 真题套卷


class PaperInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    year: int = Field(ge=1900, le=2100)
    subject: str = Field(min_length=1, max_length=100)
    score: float = Field(ge=0, le=1000, allow_inf_nan=False)
    attempt: int = Field(default=1, ge=1, le=2147483647)
    total_score: int | None = Field(default=None, ge=1, le=1000)
    elapsed_min: int | None = Field(default=None, ge=1, le=1440)
    mock_session_id: str | None = Field(default=None, min_length=1, max_length=500)
    weak_point: str | None = Field(default=None, min_length=1, max_length=100)
    error_reason: Literal["calc", "concept", "review", "method", "careless", "other"] | None = None

    @model_validator(mode="after")
    def check_scale(self):
        if self.total_score is not None and self.score > self.total_score:
            raise ValueError("得分不能超过试卷满分")
        return self


def _paper_payload(row):
    return {
        "id": row.id,
        "year": row.year,
        "subject": row.subject,
        "score": row.score,
        "total_score": row.total_score,
        "elapsed_min": row.elapsed_min,
        "mock_session_id": row.mock_session_id,
        "weak_point": row.weak_point,
        "error_reason": row.error_reason,
        "attempt": row.attempt,
        "created_at": iso(row.created_at),
    }


@router.get("/paper-scores")
def list_papers(
    after_id: int | None = Query(None, ge=0, le=2147483647),
    limit: int = Query(500, ge=1, le=500),
    year: int | None = None,
    subject: str | None = None,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    query = select(PaperScore).where(PaperScore.user_id == user.id)
    if year is not None:
        query = query.where(PaperScore.year == year)
    if subject:
        query = query.where(PaperScore.subject == subject)
    if after_id is not None:
        query = query.where(PaperScore.id > after_id).order_by(PaperScore.id)
    else:
        query = query.order_by(PaperScore.year, PaperScore.subject, PaperScore.attempt)
    rows = db.scalars(query.limit(limit)).all()
    return ok([_paper_payload(r) for r in rows])


@router.post("/paper-scores")
def create_paper(body: PaperInput, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        dup = db.scalar(
            select(PaperScore.id).where(
                PaperScore.user_id == user.id,
                PaperScore.year == body.year,
                PaperScore.subject == body.subject,
                PaperScore.attempt == body.attempt,
            )
        )
        if dup is not None:
            raise ApiError(409, 40902, "该年份该科目该刷次已有得分，请先删除再记")
        values = body.model_dump()
        if body.mock_session_id:
            values["elapsed_min"] = mock_minutes(db, user.id, body)
        row = PaperScore(user_id=user.id, **values)
        db.add(row)
        db.flush()
        db.commit()
        db.refresh(row)
        return ok({**_paper_payload(row), "stars_awarded": 0})


@router.delete("/paper-scores/{score_id}")
def delete_paper(score_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        db.delete(_owned(db, PaperScore, score_id, user.id))
        db.commit()
        return ok()


class ReviewAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation_id: str = Field(min_length=1, max_length=80)
    mistake_id: str = Field(min_length=1, max_length=500)
    expected_revision: int = Field(ge=1)
    remembered: bool


class ReviewSchedule(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation_id: str = Field(min_length=1, max_length=80)
    mistake_id: str = Field(min_length=1, max_length=500)
    expected_revision: int = Field(ge=1)
    action: Literal["pause", "resume", "defer", "restart"]
    policy: Literal["fixed", "graded", "custom"] | None = None
    intervals: list[int] | None = Field(default=None, min_length=1, max_length=8)
    due_at: int | None = None


@router.post("/mistakes/schedule")
def schedule_mistake(body: ReviewSchedule, user=Depends(get_current_user), db=Depends(get_db)):
    def build_changes():
        row = db.get(LearningRecord, (user.id, body.mistake_id), populate_existing=True)
        if not row or row.deleted or (value := json.loads(row.body)).get("type") != "mistake":
            raise ApiError(404, 40401, "错题不存在")
        if row.revision != body.expected_revision:
            raise ApiError(409, 40902, "错题已更新，请刷新排期")
        if body.action == "restart":
            if body.due_at is not None:
                raise ApiError(400, 40004, "新周期按已选策略计算到期时间")
            updated = repetition.restart(value, body.policy, body.intervals, repetition.now_ms())
        else:
            if body.policy is not None or body.intervals is not None:
                raise ApiError(400, 40004, "仅新周期可选择策略")
            updated = repetition.reschedule(value, body.action, body.due_at, repetition.now_ms())
        return [{"id": row.id, "expectedRevision": row.revision, "record": updated}]

    command = {
        "operationId": "review-schedule:" + body.operation_id,
        "schedule": body.model_dump(
            exclude={"policy", "intervals"} if body.action != "restart" else set()
        ),
    }
    result = execute_commands(db, user.id, command, build_changes=build_changes)
    return ok(result["changed"][0])


@router.get("/mistakes/due")
def due_mistakes(
    limit: int = Query(50, ge=1, le=200),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    now = repetition.now_ms()
    due = list(_due_mistakes(db, user.id, now))
    due.sort(key=lambda item: (item["due_at"], item["id"]))
    return ok({"server_time": now, "total": len(due), "items": due[:limit]})


def _due_mistakes(db, user_id, now):
    query = select(LearningRecord.id, LearningRecord.revision, LearningRecord.body).where(
        LearningRecord.user_id == user_id,
        LearningRecord.deleted == 0,
        record_type(db) == "mistake",
    )
    # 只在数据库排除明确在将来的数值。旧日期字符串须按北京时间解析。
    dialect = db.get_bind().dialect.name
    if dialect == "sqlite":
        value = func.json_extract(LearningRecord.body, "$.nextReviewAt")
        numeric = func.json_type(LearningRecord.body, "$.nextReviewAt") == "integer"
        query = query.where(case((numeric, value), else_=0) <= now)
    elif dialect == "postgresql":
        value = cast(LearningRecord.body, JSON)["nextReviewAt"]
        numeric = func.json_typeof(value) == "number"
        query = query.where(case((numeric, cast(value.as_string(), Numeric)), else_=0) <= now)

    for row in db.execute(query.execution_options(yield_per=256)):
        value = json.loads(row.body)
        at = repetition.due_ms(value)
        if at is not None and at <= now:
            yield {
                "id": row.id,
                "revision": row.revision,
                "due_at": at,
                "stage": repetition.stage_of(value),
                "subject_id": str(value.get("subjectId") or "other")[:100],
                "chapter": str(value.get("chapter") or "")[:100],
                "question": str(value.get("content") or "")[:500],
            }


@router.get("/reviews/due")
def due_reviews(
    response: Response,
    limit: int = Query(30, ge=1, le=100),
    after: str | None = Query(None, max_length=4096),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    from app.modules.study.services.due_queue import page

    response.headers["Cache-Control"] = "no-store"
    now = repetition.now_ms()
    return ok(page(db, user.id, now, _due_mistakes(db, user.id, now), limit, after))


@router.post("/mistakes/review")
def review_mistake(body: ReviewAnswer, user=Depends(get_current_user), db=Depends(get_db)):
    def build_changes():
        row = db.get(LearningRecord, (user.id, body.mistake_id), populate_existing=True)
        if not row or row.deleted or (value := json.loads(row.body)).get("type") != "mistake":
            raise ApiError(404, 40401, "错题不存在")
        if row.revision != body.expected_revision:
            raise ApiError(409, 40902, "错题已更新，请刷新后再作答")
        updated = repetition.advance(value, body.remembered, repetition.now_ms())
        return [{"id": row.id, "expectedRevision": row.revision, "record": updated}]

    command = {"operationId": "review:" + body.operation_id, "review": body.model_dump()}
    result = execute_commands(db, user.id, command, build_changes=build_changes)
    return ok(result["changed"][0])


@router.get("/study-analysis")
def study_analysis(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    evidence_offset: int = Query(0, ge=0),
    evidence_limit: int = Query(10, ge=1, le=50),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    report, _, _ = assessment(
        db,
        user,
        repetition.now_ms(),
        evidence_offset=evidence_offset,
        evidence_limit=evidence_limit,
    )
    for key in ("scores", "weak_points"):
        report[key + "_total"] = len(report[key])
        report[key] = report[key][offset : offset + limit]
    return ok(report)
