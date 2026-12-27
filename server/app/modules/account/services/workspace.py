"""独立后台身份，短会话仅与当前授权管理员、本次登录共同生效。"""

import base64
import secrets
import time

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor import InvalidToken
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from app.config import WorkspaceOperator
from app.errors import ApiError
from app.infra.services.transient import digest
from app.modules.account.services.privileged_policy import current
from app.modules.account.services.security import verify_password

COOKIE = "yanshi_workspace"
TTL = 900


def denied():
    return ApiError(403, 40318, "请验证独立后台身份和动态口令")


def operator(settings, admin):
    # 显式名单优先，空名单表示全撤销。旧配置仅绑定初始化管理员。
    if settings.workspace_operators is None:
        if not settings.admin_email or admin.email.casefold() != settings.admin_email.casefold():
            raise denied()
        try:
            return WorkspaceOperator(
                admin_id=admin.id,
                subject=settings.workspace_subject,
                password_hash=settings.workspace_password_hash,
                totp_secret=settings.workspace_totp_secret,
                access="full",
            )
        except ValueError:
            raise denied() from None
    rows = settings.workspace_operators
    for field in ("admin_id", "subject", "totp_secret"):
        if len({str(getattr(row, field)).casefold() for row in rows}) != len(rows):
            raise denied()
    for row in rows:
        if row.admin_id == admin.id:
            return row
    raise denied()


def binding(request, admin, row):
    revision = request.app.state.settings.privileged_policy_revision
    prefix = f"v{revision}:" if revision else ""
    return digest(
        f"{prefix}workspace:{row.model_dump_json()}:{admin.token_version}:{request.state.session_id}"
    )


def key(request):
    value = request.cookies.get(COOKIE, "")
    if len(value) != 43:
        raise denied()
    return "workspace:" + digest(value)


def verify(request, admin, db):
    if not current(request.app.state, db):
        raise denied()
    store = request.app.state.transient
    record = store.get(key(request))
    return check_grant(request, admin, record)


def check_grant(request, admin, record):
    row = operator(request.app.state.settings, admin)
    expected = binding(request, admin, row)
    if row.access == "overview" and (request.method, request.scope["path"]) not in {
        ("GET", "/api/v1/admin/overview"),
        ("GET", "/api/v1/owner/workspace-session"),
        ("DELETE", "/api/v1/owner/workspace-session"),
    }:
        raise denied()
    if not record:
        raise denied()
    grant, _, until = record.partition(":")
    if grant != expected or not until.isdecimal() or int(until) <= time.time():
        raise denied()
    request.state.workspace_access = row.access
    request.state.owner_subject = row.subject
    return int(until)


def open_session(request, response, admin, body, db):
    if not current(request.app.state, db):
        raise denied()
    settings = request.app.state.settings
    store = request.app.state.transient
    row = operator(settings, admin)
    grant = binding(request, admin, row)
    store.limit("workspace-ip:" + request.client.host, 10, 300)
    store.limit("workspace-login:" + digest(row.subject), 20, 300)
    if body.subject != row.subject or not verify_password(body.password, row.password_hash):
        raise denied()
    now = int(time.time())
    try:
        seed = base64.b32decode(row.totp_secret, casefold=True)
        if len(seed) < 20:
            raise denied()
        TOTP(seed, 6, SHA1(), 30).verify(body.otp.encode(), now)
    except (InvalidToken, ValueError):
        raise denied() from None
    if not store.set_once(f"owner-step:{digest(seed.hex())}:{now // 30}", "1", 90):
        raise denied()
    value = secrets.token_urlsafe(32)
    store.set("workspace:" + digest(value), grant + ":" + str(now + TTL), TTL)
    response.set_cookie(
        COOKIE,
        value,
        httponly=True,
        secure=settings.environment == "production",
        samesite="strict",
        path="/api/v1",
        max_age=TTL,
    )
    request.state.workspace_access = row.access
    request.state.owner_subject = row.subject
    return now + TTL


def commit_workspace(db, request):
    """仅用于不含外部调用的后台写事务。撤销已先提交时，业务、审计和发件箱一并回滚。"""
    from sqlalchemy import select

    from app.models import User
    from app.modules.account.services.session_security import require_active_session

    state = request.app.state
    try:
        db.flush()
        # SQLite 的实际写入已经持有写锁。PostgreSQL 同时覆盖零版还没有策略行的情况。
        if db.get_bind().dialect.name == "postgresql":
            db.connection().exec_driver_sql("LOCK TABLE privileged_policy IN SHARE MODE")
        if not current(state, db):
            raise denied()
        admin = db.scalar(
            select(User)
            .where(User.id == request.state.actor_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not admin or admin.status != "active" or admin.role != "admin":
            raise denied()
        require_active_session(request, db, {"sid": request.state.session_id})
        record = state.transient.read_locked(db, key(request))
        check_grant(request, admin, record)
        db.commit()
    except Exception:
        db.rollback()
        raise
