import secrets as _secrets
from datetime import timedelta

import bcrypt
import jwt

from app.infra.services.transient import digest
from app.models import RefreshToken
from app.serializers import iso
from app.time import utcnow

INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 去掉易混字符 0/O/1/I

REFRESH_COOKIE = "yanshi_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def set_refresh_cookie(response, token: str, settings, *, persistent: bool = True) -> None:
    """refresh token 只放 httpOnly Cookie，前端不可读。

    persistent=True 时写 Max-Age，关浏览器后仍保留；False 时使用会话
    Cookie，浏览器关闭即清除，适合公共电脑上的短会话。
    """
    options = {
        "key": REFRESH_COOKIE,
        "value": token,
        "httponly": True,
        "secure": settings.environment == "production",
        "samesite": "lax",
        "path": REFRESH_COOKIE_PATH,
    }
    if persistent:
        options["max_age"] = settings.refresh_seconds
    response.set_cookie(**options)


def clear_refresh_cookie(response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode(), hashed.encode())
    except ValueError:
        return False


def new_invite_code(n: int = 8) -> str:
    return "".join(_secrets.choice(INVITE_ALPHABET) for _ in range(n))


def issue_tokens(request, db, user, now=None, *, session_id=None, remember=True):
    """签发 access + refresh（同属一个 family，refresh 落库以便旋转/吊销）。

    remember=True 使用 30 天滑动 refresh；False 仅在本次浏览器会话保留，
    服务端凭证最多 12 小时。refresh 轮换时沿用 token 里的 remember 标记。
    """
    now = now or utcnow()
    settings = request.app.state.settings
    result = {}
    family = _secrets.token_hex(24)
    session_id = session_id or _secrets.token_hex(24)
    refresh_duration = settings.refresh_seconds if remember else settings.session_refresh_seconds
    for kind, duration in (
        ("access", settings.access_seconds),
        ("refresh", refresh_duration),
    ):
        token_id = family if kind == "refresh" else _secrets.token_hex(24)
        payload = {
            "sub": str(user.id),
            "ver": user.token_version,
            "kind": kind,
            "jti": token_id,
            "iat": now,
            "exp": now + timedelta(seconds=duration),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "fid": digest(family),
            "sid": session_id,
        }
        if kind == "refresh":
            payload["remember"] = bool(remember)
        result[kind + "_token"] = jwt.encode(payload, request.app.state.secret, algorithm="HS256")
        if kind == "refresh":
            db.add(
                RefreshToken(
                    id=digest(token_id),
                    user_id=user.id,
                    expires_at=now + timedelta(seconds=duration),
                )
            )
    return result


def issue_session(request, db, user, response, now=None, *, session_id=None, remember=True):
    """签发会话：access 返回 JSON，refresh 写入 httpOnly Cookie。"""
    tokens = issue_tokens(request, db, user, now, session_id=session_id, remember=remember)
    refresh_token = tokens.pop("refresh_token")
    set_refresh_cookie(
        response,
        refresh_token,
        request.app.state.settings,
        persistent=remember,
    )
    tokens["user"] = user_payload(user, request.app.state.settings)
    return tokens


def user_payload(user, settings=None):
    from app.modules.operations.services.features import is_vip

    if settings is None:
        from app.config import Settings

        settings = Settings()
    return {
        "is_super_admin": user.role == "admin"
        and user.email.casefold() == settings.admin_email.casefold(),
        "id": user.id,
        "email": "" if user.email.startswith("external:") else user.email,
        "nickname": user.nickname,
        "phone": user.phone or "",
        "avatar_key": user.avatar_key,
        "role": user.role,
        "status": user.status,
        "target_school": user.target_school,
        "exam_year": user.exam_year,
        "signature": user.signature or "",
        "figure_id": user.figure_id or "figure-1",
        "daily_goal_min": user.daily_goal_min,
        "exam_date": user.exam_date,
        "onboarding_state": user.onboarding_state,
        "notify_enabled": user.notify_enabled,
        "privacy_mode": bool(user.is_private_mode),
        "is_private_mode": bool(user.is_private_mode),
        "custom_motto": user.custom_motto,
        "vip_until": iso(user.vip_until),
        "vip_permanent": bool(user.vip_permanent),
        "is_vip": is_vip(user),
    }
