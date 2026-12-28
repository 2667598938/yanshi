"""注册意图和工单任一非空时都应拒绝有损降级，保留两张表和当前版本。"""

from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import text

from alembic import command
from app.database import make_database
from app.models import User
from app.models.account import RecoveryRequest, RegistrationProof
from app.time import utcnow


@pytest.mark.parametrize("kind", ["registration", "recovery"])
def test_protect_registration_and_recovery(tmp_path, monkeypatch, kind):
    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "proof.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "head")
    engine, sessions = make_database(url)
    try:
        with sessions.begin() as db:
            if kind == "registration":
                db.add(
                    RegistrationProof(
                        intent_hash="intent",
                        email_hash="email",
                        legal_version="v1",
                        expires_at=utcnow(),
                    )
                )
            else:
                db.add(
                    User(
                        id=1,
                        email="member@test.invalid",
                        password_hash="unused",
                        nickname="合成用户",
                    )
                )
                db.flush()
                db.add(
                    RecoveryRequest(
                        id="ticket",
                        operation="request",
                        owner="operator",
                        user_id=1,
                        email_hash="email",
                        credential_hash="digest",
                        version=0,
                        reason="user_request",
                        status="expired",
                        created_at=utcnow(),
                        expires_at=utcnow(),
                    )
                )
        with pytest.raises(RuntimeError, match="已有注册或恢复证据"):
            command.downgrade(config, "51db6b2c73a8")
        command.check(config)
        with sessions() as db:
            assert db.query(RegistrationProof).count() == int(kind == "registration")
            assert db.query(RecoveryRequest).count() == int(kind == "recovery")
            assert db.execute(text("PRAGMA foreign_key_check")).all() == []
    finally:
        engine.dispose()


def test_refuse_to_drop_nonempty_membership_terms(tmp_path, monkeypatch):
    from datetime import timedelta

    from app.models.commerce import MembershipTerm

    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "terms.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "head")
    engine, sessions = make_database(url)
    try:
        with sessions.begin() as db:
            db.add(User(id=1, email="member@test.invalid", password_hash="!", nickname="合成用户"))
            db.flush()
            start = utcnow()
            db.add(
                MembershipTerm(
                    source="online",
                    order_no="synthetic",
                    user_id=1,
                    starts_at=start,
                    ends_at=start + timedelta(days=30),
                )
            )
        with pytest.raises(RuntimeError, match="已有会员履约期"):
            command.downgrade(config, "b264c712b914")
        command.check(config)
        with sessions() as db:
            assert db.query(MembershipTerm).count() == 1
    finally:
        engine.dispose()
