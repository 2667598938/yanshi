"""严格场次不允许由通用同步接口写入。"""

from fastapi import APIRouter, Depends, Request, Response

from app.deps import get_current_user, get_db
from app.errors import ok
from app.infra.services.write_guard import account_write
from app.modules.study.services import exam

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
