"""Independent fixture-only issuer; there is no issuer, role mutation or identity bootstrap HTTP API."""

import hashlib
import secrets
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database import Base
from app.main import create_app
from app.models.owner import OwnerActionGrant, OwnerPrincipal, OwnerSession
from app.seed import seed
from app.tests.conftest import login
from app.time import utcnow


@pytest.fixture
def preview(tmp_path):
    cfg = Settings(
        environment="test",
        database_url=f"sqlite:///{tmp_path}/iso.sqlite",
        owner_session_preview=True,
        jwt_secret="synthetic-only-secret-for-identity-tests",
        admin_email="fixture@example.com",
        admin_password="Fixture2028",
    )
    app = create_app(cfg)
    Base.metadata.create_all(app.state.engine)
    with app.state.session_factory() as db:
        seed(db, cfg, echo=lambda *_: None)
    with TestClient(app) as c:
        yield c
    app.state.engine.dispose()


def create_session(c, role="observer", mfa=True):
    token = "ow1_" + secrets.token_urlsafe(32)
    key = hashlib.sha256(token.encode()).hexdigest()
    pid = str(uuid4())
    now = utcnow()
    with c.app.state.session_factory.begin() as db:
        db.add(
            OwnerPrincipal(
                id=pid, issuer="fixture-only", subject=pid, active=True, role=role, auth_epoch=1
            )
        )
        db.flush()
        db.add(
            OwnerSession(
                digest=key,
                principal_id=pid,
                issued_at=now,
                expires_at=now + timedelta(minutes=10),
                mfa_verified_at=now if mfa else None,
                auth_epoch=1,
            )
        )
        for action in ("session.read", "session.count_self"):
            db.add(OwnerActionGrant(principal_id=pid, action=action))
    return {"Authorization": "Bearer " + token}, pid, key


def test_dual_audiences_action_floor_and_logout(preview):
    c = preview
    member = {
        "Authorization": "Bearer " + login(c, "fixture@example.com", "Fixture2028")["access_token"]
    }
    own, pid, _ = create_session(c)
    assert c.get("/api/v1/owner/session", headers=member).status_code == 401
    for path in ("/api/v1/auth/me", "/api/v1/admin/members"):
        assert c.get(path, headers=own).status_code == 401
    reply = c.get("/api/v1/owner/session", headers=own)
    assert (
        reply.json()["data"]["principal_id"] == pid and reply.headers["cache-control"] == "no-store"
    )
    assert reply.json()["data"]["effective_actions"] == ["session.read"]
    assert reply.json()["data"]["role"] == "observer" and reply.json()["data"]["expires_at"]
    assert c.get("/api/v1/owner/sessions/count", headers=own).status_code == 403
    assert c.delete("/api/v1/owner/session", headers=own).status_code == 200
    assert c.get("/api/v1/owner/session", headers=own).status_code == 401
    assert c.get("/api/v1/auth/me", headers=member).status_code == 200
    no_mfa, _, _ = create_session(c, mfa=False)
    assert c.get("/api/v1/owner/session", headers=no_mfa).status_code == 401
    assert c.post("/api/v1/owner/session", json={"mfa": True}).status_code == 405


@pytest.mark.parametrize(
    "change,code",
    [("revoke_action", 403), ("disable_owner", 401), ("advance_epoch", 401), ("expire", 401)],
)
def test_next_request_observes_separate_db_transaction(preview, change, code):
    c = preview
    own, pid, key = create_session(c, role="operator")
    create_session(c, role="operator")  # never counted for the first principal
    assert c.get("/api/v1/owner/sessions/count", headers=own).json()["data"] == {
        "registered_sessions": 1
    }
    assert c.get("/api/v1/owner/session", headers=own).json()["data"]["effective_actions"] == [
        "session.count_self",
        "session.read",
    ]
    with c.app.state.session_factory.begin() as db:
        if change == "revoke_action":
            db.delete(db.get(OwnerActionGrant, (pid, "session.count_self")))
        if change == "disable_owner":
            db.get(OwnerPrincipal, pid).active = False
        if change == "advance_epoch":
            db.get(OwnerPrincipal, pid).auth_epoch += 1
        if change == "expire":
            db.get(OwnerSession, key).expires_at = utcnow() - timedelta(seconds=1)
    summary = c.get("/api/v1/owner/session", headers=own)
    if change == "revoke_action":
        assert summary.status_code == 200 and summary.json()["data"]["effective_actions"] == [
            "session.read"
        ]
    else:
        assert summary.status_code == 401 and "effective_actions" not in summary.text
    assert c.get("/api/v1/owner/sessions/count", headers=own).status_code == code


def test_default_closed_and_no_production_override(client, preview):
    assert client.get("/api/v1/owner/session").status_code == 404
    preview.app.state.settings.environment = "production"
    assert not preview.app.state.settings.owner_preview_available
    assert preview.get("/api/v1/owner/session").status_code == 404


def test_production_factory_never_registers_preview_even_with_flag(tmp_path):
    cfg = Settings(
        _env_file=None,
        environment="production",
        owner_session_preview=True,
        database_url=f"sqlite:///{tmp_path}/factory-only.sqlite",
        jwt_secret="synthetic-only-production-mode-test-key-00001",
        ai_key_enc_secret="separate-synthetic-only-ai-encryption-key-00001",
    )
    app = create_app(cfg)
    assert "/api/v1/owner/session" not in app.openapi()["paths"]
    app.state.engine.dispose()


def test_logout_and_minimal_owner_audit_are_atomic(preview):
    from sqlalchemy import event, select
    from sqlalchemy.exc import IntegrityError

    from app.models.owner import OwnerSessionAudit

    own, pid, key = create_session(preview)
    sessions = preview.app.state.session_factory
    path = "/api/v1/owner/session"

    def reject_insert(*args):
        raise IntegrityError("synthetic audit write failure", {}, RuntimeError())

    event.listen(OwnerSessionAudit, "before_insert", reject_insert)
    try:
        with pytest.raises(IntegrityError):
            preview.delete(path, headers=own)
    finally:
        event.remove(OwnerSessionAudit, "before_insert", reject_insert)
    with sessions() as db:
        assert db.get(OwnerSession, key).revoked_at is None
        assert db.scalars(select(OwnerSessionAudit)).all() == []
    assert preview.get(path, headers=own).status_code == 200
    assert preview.delete(path, headers=own).status_code == 200
    assert preview.delete(path, headers=own).status_code == 401
    assert preview.get(path, headers=own).status_code == 401
    with sessions() as db:
        row = db.scalars(select(OwnerSessionAudit)).one()
        assert set(row.__table__.columns.keys()) == {
            "id",
            "principal_id",
            "action",
            "result",
            "occurred_at",
        }
        assert (row.principal_id, row.action, row.result) == (pid, "session.logout", "revoked")
        assert row.occurred_at == db.get(OwnerSession, key).revoked_at
