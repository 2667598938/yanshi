"""Persistent, per-login revocation across refresh rotation and WebSocket connections."""
import re
import time
import secrets
from datetime import timedelta
from sqlalchemy import update, select
from ..errors import ApiError
from ..models import TransientState, LoginSession, RefreshToken, User
from ..time import utcnow
from . import ai_key

SID=re.compile(r'[a-f0-9]{48}')

def require_active_session(request, db, claims, *, allow_legacy=False):
    sid=claims.get('sid')
    if sid is None and allow_legacy:return  # Existing refresh cookies upgrade without a password prompt.
    if not isinstance(sid,str) or not SID.fullmatch(sid):
        raise ApiError(401,40101,'请刷新登录会话')
    row=db.get(TransientState,'session-revoked:'+sid)
    if row and row.expires_at>time.time():
        raise ApiError(401,40101,'本次登录已退出，请重新登录')
    session = db.scalar(select(LoginSession).where(LoginSession.session_key == sid).execution_options(populate_existing=True))
    if session and (str(session.user_id) != claims.get('sub') or session.token_version != claims.get('ver')
                    or session.revoked_at is not None or session.expires_at <= utcnow()):
        raise ApiError(401,40101,'本次登录已失效，请重新登录')


def device_label(request):
    # A user-agent describes a browser, not verified hardware or location.
    ua = request.headers.get('user-agent', '')[:500].lower()
    browser = next((name for mark,name in [('edg/','Edge'),('firefox/','Firefox'),('chrome/','Chrome'),('safari/','Safari')] if mark in ua), '浏览器')
    system = next((name for mark,name in [('android','Android'),('iphone','iPhone'),('ipad','iPad'),('windows','Windows'),('macintosh','macOS'),('linux','Linux')] if mark in ua), '')
    return ' · '.join(part for part in (browser, system) if part)


def record_login_session(request, db, user, now, sid):
    # Login/refresh callers commit their prior work first. Serialize issuance
    # with revocation so a refresh cannot resurrect a session after logout.
    if db.get_bind().dialect.name == 'sqlite' and not db.connection().connection.driver_connection.in_transaction:
        from ..database import begin_development_transaction
        begin_development_transaction(db)
    expected_version = user.token_version
    actor = db.scalar(select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True))
    if not actor or actor.status != 'active' or actor.token_version != expected_version:
        raise ApiError(401,40101,'请重新登录')
    require_active_session(request, db, {'sid':sid,'sub':str(user.id),'ver':expected_version})
    session = db.scalar(select(LoginSession).where(LoginSession.session_key == sid).with_for_update())
    expires = now + timedelta(seconds=max(request.app.state.settings.refresh_seconds, request.app.state.settings.access_seconds))
    if session is None:
        session = LoginSession(id=secrets.token_hex(16), user_id=user.id, session_key=sid,
                               token_version=expected_version, device_label=device_label(request),
                               created_at=now, refreshed_at=now, expires_at=expires)
        db.add(session)
    else:
        session.refreshed_at = now
        session.expires_at = max(session.expires_at, expires)
    return session

def revoke_session(request, db, claims):
    sid=claims.get('sid')
    if not isinstance(sid,str) or not SID.fullmatch(sid):return
    db.execute(update(LoginSession).where(LoginSession.session_key == sid,
                                         LoginSession.user_id == int(claims['sub']),
                                         LoginSession.revoked_at.is_(None)).values(revoked_at=utcnow()))
    settings=request.app.state.settings
    key='session-revoked:'+sid
    value=ai_key.encrypt(settings.ai_key_enc_secret or request.app.state.secret,'1',key)
    expires=max(float(claims['exp'])+60,time.time()+settings.refresh_seconds+settings.access_seconds+60)
    changed=db.execute(update(TransientState).where(TransientState.state_key==key).values(value_cipher=value,expires_at=expires)).rowcount
    if not changed:db.add(TransientState(state_key=key,value_cipher=value,expires_at=expires));db.flush()


def revoke_all_user_sessions(db, user, now):
    """Monotonic credential epoch even when a legacy writer read stale data."""
    db.flush()
    db.execute(update(User).where(User.id == user.id).values(token_version=User.token_version + 1))
    db.refresh(user, attribute_names=['token_version'])
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id).values(revoked_at=now))
    db.execute(update(LoginSession).where(LoginSession.user_id == user.id,
                                        LoginSession.revoked_at.is_(None)).values(revoked_at=now))
