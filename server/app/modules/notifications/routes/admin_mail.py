from fastapi import APIRouter, Depends, Request
from sqlalchemy import select, update

from app.deps import audit, get_admin, get_db
from app.errors import ApiError, ok
from app.models import (
    EmailJob,
    User,
)
from app.modules.account.services.workspace import commit_workspace
from app.serializers import iso
from app.time import utcnow

router = APIRouter()


@router.get("/email-jobs")
def email_jobs(status: str = "all", db=Depends(get_db)):
    if status not in {
        "all",
        "pending",
        "retry",
        "sending",
        "sent",
        "failed",
        "cancelled",
    }:
        raise ApiError(400, 40001, "邮件状态无效")
    query = select(EmailJob)
    if status != "all":
        query = query.where(EmailJob.status == status)
    rows = db.scalars(query.order_by(EmailJob.id.desc()).limit(200)).all()
    return ok(
        [
            {
                "id": row.id,
                "user_id": row.user_id,
                "recipient": row.recipient,
                "subject": row.subject,
                "status": row.status,
                "attempts": row.attempts,
                "last_error": row.last_error or "",
                "next_attempt_at": iso(row.next_attempt_at),
                "sent_at": iso(row.sent_at),
                "created_at": iso(row.created_at),
            }
            for row in rows
        ]
    )


@router.post("/email-jobs/{job_id}/retry")
def retry_email_job(job_id: int, request: Request, db=Depends(get_db), admin=Depends(get_admin)):
    row = db.get(EmailJob, job_id)
    if not row:
        raise ApiError(404, 40401, "邮件任务不存在")
    if row.status not in {"failed", "retry"}:
        raise ApiError(409, 40901, "该任务不处于可重试状态")
    user = db.get(User, row.user_id)
    if not user or user.status == "deleted":
        raise ApiError(400, 40001, "账号已注销，不能重发")
    # A worker can claim the task between reading the list and manual retry.
    changed = db.execute(
        update(EmailJob)
        .where(
            EmailJob.id == job_id,
            EmailJob.status == row.status,
            EmailJob.attempts == row.attempts,
            EmailJob.lease_token.is_(None),
        )
        .values(
            status="pending", attempts=0, locked_at=None, next_attempt_at=utcnow(), last_error=""
        )
    ).rowcount
    if changed != 1:
        raise ApiError(409, 40901, "邮件任务已变化，请刷新后核对")
    audit(db, request, "email.retry", user_id=row.user_id, detail=str(job_id))
    commit_workspace(db, request)
    return ok({"queued": True})
