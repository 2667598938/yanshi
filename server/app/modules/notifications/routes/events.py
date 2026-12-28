"""实时事件：短期票据与用户级 SSE 流。"""

import asyncio
import json
import secrets
import time
from datetime import timedelta

import jwt
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.deps import decode, get_current_user
from app.errors import ApiError, ok
from app.models import Message, Notice, User
from app.modules.account.services.session_security import require_active_session
from app.time import utcnow

router = APIRouter(prefix="/api/v1/events", tags=["events"])


def _ticket(request, user):
    settings = request.app.state.settings
    now = utcnow()
    payload = {
        "sub": str(user.id),
        "ver": user.token_version,
        "kind": "events",
        "sid": request.state.session_id,
        "jti": secrets.token_hex(16),
        "iat": now,
        "exp": now + timedelta(seconds=60),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    token = jwt.encode(payload, request.app.state.secret, algorithm="HS256")
    return {"ticket": token, "expires_in": 60}


@router.post("/ticket")
def issue_ticket(request: Request, user=Depends(get_current_user)):
    return ok(_ticket(request, user))


def _notice_revision(db):
    # Publication changes a version, even when an older draft gets published.
    # Keep revoked publications in the revision so their removal also refreshes the UI.
    # A scheduled start or expiry does not change the stored version. Count
    # each boundary separately: two notices can trade places at the same time.
    now = utcnow()
    return db.execute(
        select(
            func.coalesce(func.sum(Notice.version), 0),
            func.count().filter(Notice.status == "published", Notice.starts_at <= now),
            func.count().filter(Notice.status == "published", Notice.ends_at <= now),
        ).where(Notice.published_at.is_not(None))
    ).one()


def _require_recipient(request, db, data):
    user = db.get(User, int(data["sub"]))
    if not user or user.token_version != data["ver"] or user.status in ("banned", "deleted"):
        raise ApiError(401, 40101, "实时连接票据无效")
    require_active_session(request, db, data)
    return user.id


@router.get("/stream")
async def stream(request: Request, ticket: str = ""):
    data = decode(request, ticket, "events")
    factory = request.app.state.session_factory
    with factory() as db:
        user_id = _require_recipient(request, db, data)
        last_message_id = (
            db.scalar(select(func.max(Message.id)).where(Message.user_id == user_id)) or 0
        )
        last_notice_revision = _notice_revision(db)
        unread = db.scalar(
            select(func.count(Message.id)).where(
                Message.user_id == user_id, Message.is_read.is_(False)
            )
        )

    # End normally so EventSource obtains a fresh ticket via the existing retry path.
    end_at = time.monotonic() + request.app.state.settings.access_seconds

    async def events():
        sent_message = int(last_message_id)
        sent_notice_revision = last_notice_revision
        ticks = 0
        yield "retry: 4000\n\n"
        try:
            with factory() as db:
                _require_recipient(request, db, data)
        except ApiError as exc:
            if exc.status != 401:
                raise
            yield 'event: expired\ndata: {"reason": "session"}\n\n'
            return
        yield f"event: ready\ndata: {json.dumps({'unread': int(unread or 0)}, ensure_ascii=False)}\n\n"
        while True:
            if await request.is_disconnected():
                break
            await asyncio.sleep(2)
            if time.monotonic() >= end_at:
                return
            ticks += 1
            try:
                with factory() as db:
                    rows = db.scalars(
                        select(Message)
                        .where(Message.user_id == user_id, Message.id > sent_message)
                        .order_by(Message.id.asc())
                        .limit(20)
                    ).all()
                    notice_revision = _notice_revision(db)
                    # Check each outgoing batch, and once a minute while idle.
                    # Do not retain a DB connection across a slow client's reads.
                    if rows or notice_revision != sent_notice_revision or ticks % 30 == 0:
                        _require_recipient(request, db, data)
                    frames = []
                    for row in rows:
                        payload = {
                            "id": row.id,
                            "title": row.title,
                            "kind": row.kind,
                            "notice_id": row.notice_id,
                            "created_at": row.created_at.isoformat() if row.created_at else None,
                        }
                        frames.append(
                            f"event: message\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                        )
                    if notice_revision != sent_notice_revision:
                        # Only send a refresh signal, never a targeted notice title.
                        frames.append('event: notice\ndata: {"refresh": true}\n\n')
                    if rows:
                        sent_message = rows[-1].id
                    sent_notice_revision = notice_revision
            except ApiError as exc:
                if exc.status != 401:
                    raise
                yield 'event: expired\ndata: {"reason": "session"}\n\n'
                break
            except SQLAlchemyError:
                # Retry a transient read failure without disclosing its details.
                yield 'event: warning\ndata: {"retry": true}\n\n'
                continue
            if frames:
                yield "".join(frames)
            if ticks % 8 == 0:
                yield ": keep-alive\n\n"

    headers = {
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
        "Connection": "keep-alive",
    }
    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers=headers,
    )
