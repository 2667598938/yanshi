"""Exercise the real SQLite startup writer independently of the offline wallet fixture."""

from datetime import timedelta
from threading import Event
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event

from app.config import Settings
from app.database import Base
from app.main import create_app
from app.models import LoginLog, RefreshToken, TransientState, User
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.seed import seed
from app.services import ai_wallet
from app.tests.conftest import login
from app.time import utcnow


def test_first_wallet_login_overlaps_startup_cleanup(tmp_path, monkeypatch):
    settings = Settings(
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'wallet.sqlite'}",
        ai_isolated_wallet_enabled=True,
        ai_isolated_wallet_model_id=str(uuid4()),
        jwt_secret="fixture-only-signing-secret-32-bytes",
        ai_key_enc_secret="fixture-only-ai-encryption-secret-32-bytes",
        admin_email="wallet-admin@example.com",
        admin_password="Admin2028",
        mail_directory=tmp_path / "mail",
        image_directory=tmp_path / "uploads",
    )
    app = create_app(settings)
    engine = app.state.engine
    Base.metadata.create_all(engine)
    with app.state.session_factory() as db:
        seed(db, settings, echo=lambda *_: None)
        admin_id = db.query(User).filter_by(email=settings.admin_email).one().id
        member = User(email="other@example.invalid", nickname="other", password_hash="unused")
        db.add(member)
        db.add(
            TransientState(state_key="expired-wallet-fixture", value_cipher="unused", expires_at=0)
        )
        db.commit()

        now = utcnow()
        expired = ai_wallet.grant(db, admin_id, admin_id, "first", 30, now + timedelta(hours=1))
        active = ai_wallet.grant(db, member.id, admin_id, "second", 70, now + timedelta(days=1))

    monkeypatch.setattr(ai_wallet, "utcnow", lambda: now + timedelta(hours=2))
    cleanup_started = Event()
    login_started = Event()
    sweep_done = Event()
    overlap = []

    @event.listens_for(engine, "after_cursor_execute")
    def hold_cleanup(conn, cursor, sql, params, context, many):
        # Hold the real write transaction until login tries to take its own lock.
        if (
            sql.startswith("DELETE FROM transient_states")
            and not cleanup_started.is_set()
            and cursor.rowcount == 1
            and cursor.connection.in_transaction
        ):
            cleanup_started.set()
            overlap.append(login_started.wait(timeout=10))

    @event.listens_for(engine, "before_cursor_execute")
    def observe_login(conn, cursor, sql, params, context, many):
        if sql == "BEGIN IMMEDIATE" and cleanup_started.is_set():
            login_started.set()

    sweep = ai_wallet.sweep_expired

    def finish_startup(*args, **kwargs):
        result = sweep(*args, **kwargs)
        sweep_done.set()
        return result

    monkeypatch.setattr(ai_wallet, "sweep_expired", finish_startup)
    try:
        with TestClient(app) as client:
            assert cleanup_started.wait(timeout=15)
            assert login(client, settings.admin_email, settings.admin_password)["access_token"]
            assert sweep_done.wait(timeout=15)
            assert overlap == [True]
            assert app.state.transient.get("login-request:testclient") == "1"
        # A second sweep must not expire the same units twice or touch the other account.
        sweep(app.state.session_factory)
        with app.state.session_factory() as db:
            assert db.get(AIWalletBucket, expired).available == 0
            assert db.get(AIWalletBucket, active).available == 70
            entries = db.query(AIWalletEvent).order_by(AIWalletEvent.id)
            assert [
                (e.bucket_id, e.kind, e.available_delta, e.reserved_delta) for e in entries
            ] == [
                (expired, "grant", 30, 0),
                (active, "grant", 70, 0),
                (expired, "expire", -30, 0),
            ]
            assert db.get(TransientState, "expired-wallet-fixture") is None
            assert db.query(LoginLog).one().result == "success"
            assert db.query(RefreshToken).count() == 1
    finally:
        login_started.set()
        engine.dispose()
