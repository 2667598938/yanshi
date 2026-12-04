"""Member-owned login sessions. Independent Owner security remains separate."""
from datetime import timezone
from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy import case, func, select

from ..database import begin_development_transaction
from ..deps import audit, clock, decode, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import LoginSession
from ..schemas.account import OAuthBindingInput
from ..serializers import iso
from ..services.auth_binding import binding_actor, verify_retained_password
from ..services.security import clear_refresh_cookie
from ..services.session_security import revoke_session

router = APIRouter(prefix='/api/v1/auth/sessions', tags=['account-sessions'])


@router.get('')
def list_sessions(request: Request, page: int = Query(default=1, ge=1, le=100000),
                  user=Depends(get_current_user), db=Depends(get_db)):
    if user.role == 'admin':
        raise ApiError(403,40301,'后台身份请使用独立的安全管理流程')
    claims = decode(request, request.headers['authorization'][7:], 'access')
    sid = claims['sid']
    filters = (LoginSession.user_id == user.id, LoginSession.token_version == user.token_version,
               LoginSession.revoked_at.is_(None), LoginSession.expires_at > clock(request))
    total = db.scalar(select(func.count()).select_from(LoginSession).where(*filters))
    rows = db.scalars(select(LoginSession).where(*filters).order_by(
        case((LoginSession.session_key == sid, 0), else_=1), LoginSession.refreshed_at.desc(),
        LoginSession.id).offset((page-1)*20).limit(20)).all()
    return ok({'items': [{'id': row.id, 'label': row.device_label,
                         'current': row.session_key == sid, 'created_at': iso(row.created_at),
                         'refreshed_at': iso(row.refreshed_at), 'expires_at': iso(row.expires_at)} for row in rows],
               'page': page, 'total': total, 'has_more': page*20 < total,
               # Old grants did not persist a SID mapping. Never invent their devices.
               'legacy_sessions_may_be_unlisted': True})


@router.post('/{session_id}/revoke')
def revoke_owned_session(body: OAuthBindingInput, request: Request, response: Response,
                         session_id: str = Path(pattern=r'^[a-f0-9]{32}$'),
                         user=Depends(get_current_user), db=Depends(get_db)):
    request.app.state.transient.limit(f'session-revoke:{user.id}', 5, 300)
    db.rollback()  # Discard the dependency's read snapshot before taking a write lock.
    begin_development_transaction(db)
    actor, claims = binding_actor(request, db, require_access=True)
    verify_retained_password(actor, body.password)
    row = db.scalar(select(LoginSession).where(LoginSession.id == session_id,
                    LoginSession.user_id == actor.id).with_for_update())
    if row is None:
        raise ApiError(404,40401,'登录会话不存在')
    current = row.session_key == claims['sid']
    already_revoked = row.revoked_at is not None
    if not already_revoked:
        # Keep the old SID tombstone too: rolling back application code must
        # not reactivate a session withdrawn by this new management endpoint.
        revoke_session(request, db, {'sid': row.session_key, 'sub': str(actor.id),
                                    'exp': row.expires_at.replace(tzinfo=timezone.utc).timestamp()})
        audit(db, request, 'auth.session_revoke', user_id=actor.id, detail=row.id)
    db.commit()
    db.refresh(row)
    if current:
        clear_refresh_cookie(response)
    return ok({'revoked': True, 'session_id': row.id, 'label': row.device_label,
               'current': current, 'already_revoked': already_revoked, 'revoked_at': iso(row.revoked_at)})
