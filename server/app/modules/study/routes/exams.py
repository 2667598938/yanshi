"""严格场次不允许由通用同步接口写入。"""

from fastapi import APIRouter, Depends, Query, Request, Response

from app.deps import get_current_user, get_db
from app.errors import ok
from app.infra.services.write_guard import account_write
from app.modules.study.services import exam, exam_scores

router = APIRouter(prefix="/strict-exams")


@router.get("/latest")
def current(
    request: Request, response: Response, user=Depends(get_current_user), db=Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    with account_write(db, user.id):
        return ok(exam.view(db, exam.latest(db, user.id), request.state.session_id))


@router.post("")
def start(request: Request, body: exam.Start, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        return ok(exam.start(db, user.id, request.state.session_id, body))


@router.post("/{attempt_id}")
def change(
    attempt_id: str,
    request: Request,
    body: exam.Change,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    with account_write(db, user.id):
        return ok(exam.change(db, user.id, request.state.session_id, attempt_id, body))


@router.get("/history")
def history(response: Response, user=Depends(get_current_user), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    with account_write(db, user.id):
        return ok(exam.history(db, user.id))


@router.get("/history/{attempt_id}")
def sealed(
    attempt_id: str,
    request: Request,
    response: Response,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    with account_write(db, user.id):
        return ok(exam.sealed(db, user.id, request.state.session_id, attempt_id))


@router.get("/{attempt_id}/scores")
def score_history(
    attempt_id: str,
    response: Response,
    before_version: int | None = Query(default=None, ge=1, le=2147483647),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    with account_write(db, user.id):
        return ok(exam_scores.history(db, user.id, attempt_id, before_version))


@router.post("/{attempt_id}/scores")
def confirm_score(
    attempt_id: str,
    body: exam_scores.Confirmation,
    response: Response,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    with account_write(db, user.id):
        return ok(exam_scores.confirm(db, user.id, attempt_id, body))
