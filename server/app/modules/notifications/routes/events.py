"""实时事件：短期票据与用户级 SSE 流。"""

import asyncio
import json
import secrets
from datetime import timedelta

import jwt
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.deps import decode, get_current_user
from app.errors import ApiError, ok
from app.models import Message, Notice, User
from app.time import utcnow

router = APIRouter(prefix="/api/v1/events", tags=["events"])


def _ticket(request, user):
    settings = request.app.state.settings
    now = utcnow()
    payload = {
        "sub": str(user.id),
        "ver": user.token_version,
        "kind": "events",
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
    return db.scalar(
        select(func.coalesce(func.sum(Notice.version), 0)).where(Notice.published_at.is_not(None))
    )


@router.get("/stream")
async def stream(request: Request, ticket: str):
    data = decode(request, ticket, "events")
    factory = request.app.state.session_factory
    with factory() as db:
        user = db.get(User, int(data["sub"]))
        if (
            not user
            or user.token_version != data.get("ver")
            or user.status in ("banned", "deleted")
        ):
            raise ApiError(401, 40101, "实时连接票据无效")
        last_message_id = (
            db.scalar(select(func.max(Message.id)).where(Message.user_id == user.id)) or 0
        )
        last_notice_revision = _notice_revision(db)
        unread = db.scalar(
            select(func.count(Message.id)).where(
                Message.user_id == user.id, Message.is_read.is_(False)
            )
        )
        user_id = user.id

    async def events():
        sent_message = int(last_message_id)
        sent_notice_revision = last_notice_revision
        ticks = 0
        yield "retry: 4000\n\n"
        yield f"event: ready\ndata: {json.dumps({'unread': int(unread or 0)}, ensure_ascii=False)}\n\n"
        while True:
            if await request.is_disconnected():
                break
            await asyncio.sleep(2)
            ticks += 1
            if ticks % 30 == 0:
                with factory() as db:
                    current = db.get(User, user_id)
                    if (
                        not current
                        or current.token_version != data.get("ver")
                        or current.status in ("banned", "deleted")
                    ):
                        yield 'event: expired\ndata: {"reason": "session"}\n\n'
                        break
            try:
                with factory() as db:
                    rows = db.scalars(
                        select(Message)
                        .where(Message.user_id == user_id, Message.id > sent_message)
                        .order_by(Message.id.asc())
                        .limit(20)
                    ).all()
                    for row in rows:
                        sent_message = max(sent_message, row.id)
                        payload = {
                            "id": row.id,
                            "title": row.title,
                            "kind": row.kind,
                            "notice_id": row.notice_id,
                            "created_at": row.created_at.isoformat() if row.created_at else None,
                        }
                        yield f"event: message\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    notice_revision = _notice_revision(db)
                    if notice_revision != sent_notice_revision:
                        sent_notice_revision = notice_revision
                        # 公告标题可能只对定向人群可见，事件里只给刷新信号。
                        yield f"event: notice\ndata: {json.dumps({'refresh': True})}\n\n"
            except Exception:
                # 数据库短暂不可用时保持连接，下一轮继续；不向客户端泄露异常。
                yield 'event: warning\ndata: {"retry": true}\n\n'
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
