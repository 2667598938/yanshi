"""Nonproduction session-boundary preview; no credential issuance or MFA assertions accepted."""

import hashlib
import re
from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select, update

from ..deps import get_db
from ..errors import ApiError, ok
from ..models.owner import OwnerActionGrant, OwnerPrincipal, OwnerSession, OwnerSessionAudit
from ..time import utcnow

router = APIRouter(prefix="/api/v1/owner", tags=["isolated-owner-preview"])
ACTIONS = {
    "observer": {"session.read"},
    "operator": {"session.read", "session.count_self"},
}


def context(request: Request, response: Response, db=Depends(get_db)):
    if not request.app.state.settings.owner_preview_available:
        raise ApiError(404, 40401, "未开放")
    response.headers["Cache-Control"] = "no-store"
    header = request.headers.get("authorization", "")
    error = ApiError(401, 40101, "需要独立后台身份验证")
    if not re.fullmatch(r"Bearer ow1_[A-Za-z0-9_-]{43}", header):
        raise error
    fingerprint = hashlib.sha256(header[7:].encode("ascii")).hexdigest()
    now = utcnow()
    pair = db.execute(
        select(OwnerSession, OwnerPrincipal)
        .join(OwnerPrincipal)
        .where(
            OwnerSession.digest == fingerprint,
            OwnerSession.revoked_at.is_(None),
            OwnerPrincipal.active.is_(True),
            OwnerSession.auth_epoch == OwnerPrincipal.auth_epoch,
            OwnerSession.mfa_verified_at.is_not(None),
            OwnerSession.issued_at <= now,
            OwnerSession.expires_at > now,
        )
    ).one_or_none()
    if pair is None:
        raise error
    session, principal = pair
    if not (
        session.issued_at - timedelta(minutes=5) <= session.mfa_verified_at <= session.issued_at
        and session.expires_at <= session.issued_at + timedelta(minutes=15)
    ):
        raise error
    return session, principal


def allows_action(db, principal, action):
    return (
        action in ACTIONS.get(principal.role, ())
        and db.get(OwnerActionGrant, (principal.id, action)) is not None
    )


def require_action(action):
    def check(pair=Depends(context), db=Depends(get_db)):
        session, principal = pair
        if not allows_action(db, principal, action):
            raise ApiError(403, 40301, "后台动作未授权")
        return session, principal

    return check


@router.get("/session")
def me(pair=Depends(require_action("session.read")), db=Depends(get_db)):
    session, principal = pair
    return ok(
        {
            "principal_id": principal.id,
            "role": principal.role,
            # A display snapshot only; each operation still enforces its own guard.
            "effective_actions": [
                action
                for action in ("session.count_self", "session.read")
                if allows_action(db, principal, action)
            ],
            "expires_at": session.expires_at.isoformat() + "Z",
        }
    )


@router.get("/sessions/count")
def count_own(pair=Depends(require_action("session.count_self")), db=Depends(get_db)):
    # Count stored registrations (including revoked), not authenticated/online humans.
    return ok(
        {
            "registered_sessions": db.scalar(
                select(func.count())
                .select_from(OwnerSession)
                .where(OwnerSession.principal_id == pair[1].id)
            )
        }
    )


@router.delete("/session")
def logout(pair=Depends(context), db=Depends(get_db)):
    at = utcnow()
    revoked = db.scalar(
        update(OwnerSession)
        .where(OwnerSession.digest == pair[0].digest, OwnerSession.revoked_at.is_(None))
        .values(revoked_at=at)
        .returning(OwnerSession.principal_id)
    )
    if revoked is None:
        raise ApiError(401, 40101, "需要独立后台身份验证")
    db.add(
        OwnerSessionAudit(
            principal_id=revoked, action="session.logout", result="revoked", occurred_at=at
        )
    )
    db.commit()
    return ok()
