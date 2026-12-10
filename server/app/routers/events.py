"""实时事件：短期单次票据与用户级 SSE 流。

安全与性能约定：
- 票据 30 秒有效且单次使用（jti 经共享临时状态原子消费），即使票据随
  EventSource 的 query 进入代理/访问日志，事后也无法重放；前端 onerror
  本就会重新取票重连，与单次使用兼容。
- 票据绑定签发时的登录会话 sid；轮询时校验会话撤销（登出/改密/封禁），
  撤销后在一个轮询周期内下发 expired 并断开。
- 每用户并发连接上限（本进程内计数；多进程部署时为每进程上限）。
- 所有同步 DB 访问都经 anyio.to_thread 执行，不阻塞事件循环。
"""

import asyncio
import json
import logging
import secrets
import threading
from datetime import timedelta

import anyio
import jwt
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from ..deps import decode, get_current_user
from ..errors import ApiError, ok
from ..models import Message, Notice, User
from ..services.transient import digest
from ..time import utcnow

router = APIRouter(prefix="/api/v1/events", tags=["events"])
logger = logging.getLogger("yanshi.events")

TICKET_TTL_SECONDS = 30
POLL_SECONDS = 2.0
MAX_CONNECTIONS_PER_USER = 5

_connections_lock = threading.Lock()
_connections: dict[int, set[str]] = {}


def _register_connection(user_id: int, conn_id: str) -> bool:
    with _connections_lock:
        current = _connections.setdefault(user_id, set())
        if len(current) >= MAX_CONNECTIONS_PER_USER:
            return False
        current.add(conn_id)
        return True


def _unregister_connection(user_id: int, conn_id: str) -> None:
    with _connections_lock:
        current = _connections.get(user_id)
        if current is not None:
            current.discard(conn_id)
            if not current:
                _connections.pop(user_id, None)


def _ticket(request, user, sid):
    settings = request.app.state.settings
    now = utcnow()
    payload = {
        "sub": str(user.id),
        "ver": user.token_version,
        "kind": "events",
        "jti": secrets.token_hex(16),
        "sid": sid,
        "iat": now,
        "exp": now + timedelta(seconds=TICKET_TTL_SECONDS),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    token = jwt.encode(payload, request.app.state.secret, algorithm="HS256")
    return {"ticket": token, "expires_in": TICKET_TTL_SECONDS}


@router.post("/ticket")
def issue_ticket(request: Request, user=Depends(get_current_user)):
    # get_current_user 已校验 access 会话有效；把 sid 绑进票据，
    # 使登出撤销能传导到 SSE 连接。
    header = request.headers.get("authorization", "")
    claims = decode(request, header[7:], "access")
    return ok(_ticket(request, user, claims.get("sid")))


def _notice_revision(db):
    # Publication changes a version, even when an older draft gets published.
    # Keep revoked publications in the revision so their removal also refreshes the UI.
    return db.scalar(
        select(func.coalesce(func.sum(Notice.version), 0)).where(Notice.published_at.is_not(None))
    )


def _session_revoked(request, db, data) -> bool:
    """用户不存在/版本变化/封禁，或登录会话已被撤销（登出）时返回 True。"""
    user = db.get(User, int(data["sub"]))
    if not user or user.token_version != data.get("ver") or user.status in ("banned", "deleted"):
        return True
    from ..services.session_security import require_active_session

    try:
        require_active_session(request, db, data)
    except ApiError:
        return True
    return False


def _snapshot(request, data):
    """建连时的一次性快照（同步 DB，须在线程池中调用）。"""
    factory = request.app.state.session_factory
    with factory() as db:
        if _session_revoked(request, db, data):
            raise ApiError(401, 40101, "实时连接票据无效")
        user_id = int(data["sub"])
        last_message_id = (
            db.scalar(select(func.max(Message.id)).where(Message.user_id == user_id)) or 0
        )
        unread = db.scalar(
            select(func.count(Message.id)).where(
                Message.user_id == user_id, Message.is_read.is_(False)
            )
        )
        return user_id, int(last_message_id), _notice_revision(db), int(unread or 0)


def _poll(request, data, sent_message, sent_notice_revision):
    """单轮轮询（同步 DB，须在线程池中调用）。

    返回 (revoked, message_payloads, new_sent_message, notice_revision)。
    """
    factory = request.app.state.session_factory
    user_id = int(data["sub"])
    with factory() as db:
        if _session_revoked(request, db, data):
            return True, [], sent_message, sent_notice_revision
        rows = db.scalars(
            select(Message)
            .where(Message.user_id == user_id, Message.id > sent_message)
            .order_by(Message.id.asc())
            .limit(20)
        ).all()
        payloads = []
        for row in rows:
            sent_message = max(sent_message, row.id)
            payloads.append(
                {
                    "id": row.id,
                    "title": row.title,
                    "kind": row.kind,
                    "notice_id": row.notice_id,
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                }
            )
        return False, payloads, sent_message, _notice_revision(db)


@router.get("/stream")
async def stream(request: Request, ticket: str):
    data = decode(request, ticket, "events")
    user_id, last_message_id, last_notice_revision, unread = await anyio.to_thread.run_sync(
        _snapshot, request, data
    )
    conn_id = secrets.token_hex(8)
    if not _register_connection(user_id, conn_id):
        raise ApiError(429, 42901, "实时连接过多，请关闭其他标签页后重试")
    try:
        # 单次使用：原子消费 jti，重放（包括日志泄露后的复用）直接拒绝。
        # 放在连接上限检查之后，避免超限拒绝时白白烧掉票据。
        consumed = await anyio.to_thread.run_sync(
            request.app.state.transient.set_once,
            "events-ticket-used:" + digest(str(data["jti"])),
            "1",
            TICKET_TTL_SECONDS + 60,
        )
        if not consumed:
            raise ApiError(401, 40101, "实时连接票据已使用，请重新获取")
    except BaseException:
        _unregister_connection(user_id, conn_id)
        raise

    async def events():
        sent_message = last_message_id
        sent_notice_revision = last_notice_revision
        ticks = 0
        try:
            yield "retry: 4000\n\n"
            yield (
                "event: ready\n"
                f"data: {json.dumps({'unread': unread}, ensure_ascii=False)}\n\n"
            )
            while True:
                if await request.is_disconnected():
                    break
                await asyncio.sleep(POLL_SECONDS)
                ticks += 1
                try:
                    revoked, payloads, sent_message, notice_revision = (
                        await anyio.to_thread.run_sync(
                            _poll, request, data, sent_message, sent_notice_revision
                        )
                    )
                except Exception:
                    # 数据库短暂不可用时保持连接，下一轮继续；不向客户端泄露异常。
                    logger.warning("events poll failed user_id=%s", user_id, exc_info=True)
                    yield 'event: warning\ndata: {"retry": true}\n\n'
                    continue
                if revoked:
                    yield 'event: expired\ndata: {"reason": "session"}\n\n'
                    break
                for payload in payloads:
                    yield (
                        "event: message\n"
                        f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    )
                if notice_revision != sent_notice_revision:
                    sent_notice_revision = notice_revision
                    # 公告标题可能只对定向人群可见，事件里只给刷新信号。
                    yield f"event: notice\ndata: {json.dumps({'refresh': True})}\n\n"
                if ticks % 8 == 0:
                    yield ": keep-alive\n\n"
        finally:
            _unregister_connection(user_id, conn_id)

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
