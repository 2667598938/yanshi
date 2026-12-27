"""独立后台身份，短会话仅与当前授权管理员、本次登录共同生效。"""

import base64
import secrets
import time

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor import InvalidToken
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from app.errors import ApiError
from app.infra.services.transient import digest
from app.modules.account.services.security import verify_password

COOKIE = "yanshi_workspace"
TTL = 900


def denied():
    return ApiError(403, 40318, "请验证独立后台身份和动态口令")


def fingerprint(settings):
    identity = settings.workspace_subject
    password = settings.workspace_password_hash
    secret = settings.workspace_totp_secret
    if not identity or not password or not secret:
        raise denied()
    return digest("|".join(("workspace", identity, password, secret)))


def binding(request, admin):
    return digest(
        f"{fingerprint(request.app.state.settings)}:{admin.id}:{admin.token_version}:{request.state.session_id}"
    )


def key(request):
    value = request.cookies.get(COOKIE, "")
    if len(value) != 43:
        raise denied()
    return "workspace:" + digest(value)


def verify(request, admin):
    store = request.app.state.transient
    record = store.get(key(request))
    expected = binding(request, admin)
    if not record:
        raise denied()
    grant, _, until = record.partition(":")
    if grant != expected or not until.isdecimal() or int(until) <= time.time():
        raise denied()
    request.state.owner_subject = request.app.state.settings.workspace_subject
    return int(until)


def open_session(request, response, admin, body):
    settings = request.app.state.settings
    store = request.app.state.transient
    grant = binding(request, admin)
    store.limit("workspace-ip:" + request.client.host, 10, 300)
    store.limit("workspace-login:" + fingerprint(settings), 20, 300)
    if body.subject != settings.workspace_subject or not verify_password(
        body.password, settings.workspace_password_hash
    ):
        raise denied()
    now = int(time.time())
    try:
        seed = base64.b32decode(settings.workspace_totp_secret, casefold=True)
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
    return now + TTL
