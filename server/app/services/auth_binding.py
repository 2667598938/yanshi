"""Bind an external identity to a freshly verified, existing user session."""
from sqlalchemy import select

from ..deps import clock, decode
from ..errors import ApiError
from ..models import RefreshToken, User
from .security import REFRESH_COOKIE, verify_password
from .session_security import require_active_session
from .transient import digest


def binding_actor(request, db, context=None, *, require_access=False):
    token = request.cookies.get(REFRESH_COOKIE, '')
    if not token:
        raise ApiError(401, 40101, '请重新登录后管理账号安全')
    claims = decode(request, token, 'refresh')
    require_active_session(request, db, claims)
    try:
        uid = int(claims['sub'])
    except (ValueError, TypeError):
        raise ApiError(401, 40101, '请重新登录') from None
    if context and (uid != context.get('user_id') or claims['sid'] != context.get('sid') or claims['ver'] != context.get('ver')):
        raise ApiError(401, 40101, '当前会话已变化，请重新发起绑定')
    if require_access:
        header = request.headers.get('authorization', '')
        if not header.startswith('Bearer '):
            raise ApiError(401, 40101, '请先登录')
        access = decode(request, header[7:], 'access')
        require_active_session(request, db, access)
        if any(access.get(key) != claims.get(key) for key in ('sub', 'sid', 'ver')):
            raise ApiError(401, 40101, '当前会话已变化，请重新登录')
    user = db.scalar(select(User).where(User.id == uid).with_for_update().execution_options(populate_existing=True))
    refresh = db.get(RefreshToken, digest(claims['jti']), populate_existing=True)
    if (not user or user.status != 'active' or user.token_version != claims['ver']
            or not refresh or refresh.user_id != uid or refresh.revoked_at is not None
            or refresh.expires_at <= clock(request)):
        raise ApiError(401, 40101, '本次登录已失效，请重新登录')
    # The legacy administrator is not an independent Owner principal with MFA.
    # Do not extend its credentials through an ordinary-user binding endpoint.
    if user.role == 'admin':
        raise ApiError(403, 40301, '后台身份请使用独立的安全管理流程')
    request.state.actor_id = user.id
    return user, claims


def verify_retained_password(user, password):
    if not verify_password(password.get_secret_value(), user.password_hash):
        raise ApiError(400, 40001, '当前密码验证失败，登录方式未改变')
