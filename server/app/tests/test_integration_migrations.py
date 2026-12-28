"""Exercise the identical revision ID with its two historical parent chains."""

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text

from alembic import command
from app.database import make_database
from app.models import AIConversation, User
from app.models.commerce import CommerceOrder, CommerceProduct, CommerceRefund


@pytest.mark.parametrize("source", ["modules", "supplier", "partial", "no_index", "held"])
def test_converge_existing_heads(tmp_path, monkeypatch, source):
    root = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + str(tmp_path / "old.sqlite")
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    scripts = ScriptDirectory.from_config(cfg)
    assert len(scripts.get_heads()) == 1
    engine, sessions = make_database(url)
    if source in ("modules", "no_index"):
        command.upgrade(cfg, "ce46b8a31d72")
    else:
        # Build the original #299 graph, where the branch tables followed e3 directly.
        command.upgrade(cfg, "e3f4a5b6c7d8")
        with engine.begin() as db, Operations.context(MigrationContext.configure(db)):
            scripts.get_revision("51db6b2c73a8").module.upgrade()
            if source == "partial":
                scripts.get_revision("adc0e2b6d419").module.upgrade()
        command.stamp(cfg, "51db6b2c73a8")
        command.upgrade(cfg, "b31a4d8e76c2")
    with sessions.begin() as db:
        db.add(User(id=1, email="fixture@test.invalid", password_hash="unused", nickname="验收"))
        db.flush()
        db.add(AIConversation(id=7, user_id=1))
        db.flush()
        db.execute(
            text(
                "INSERT INTO ai_conversation_branches (conversation_id, request_id) VALUES (7,'original')"
            )
        )
        if source == "no_index":
            db.execute(text("DROP INDEX uq_v3_paper_mock_session"))
        if source == "held":
            db.add(CommerceProduct(id=99, sku="old", kind="token", title="额度", price_cents=100))
            db.flush()
            db.add(
                CommerceOrder(
                    id=1,
                    order_no="old",
                    user_id=1,
                    product_id=99,
                    product_snapshot={},
                    amount_cents=100,
                )
            )
            db.flush()
            db.add(
                CommerceRefund(
                    refund_no="old",
                    order_id=1,
                    user_id=1,
                    amount_cents=100,
                    reason="旧库",
                    status="processing",
                    held_units=1,
                )
            )
    if source in ("partial", "no_index", "held"):
        expected = "仍有冻结" if source == "held" else "前置结构不完整"
        with pytest.raises(RuntimeError, match=expected):
            command.upgrade(cfg, "head")
        with engine.connect() as db:
            old = "ce46b8a31d72" if source == "no_index" else "b31a4d8e76c2"
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == old
            if source == "held":
                inventory = (root / "scripts/legacy_refund_holds.sql").read_text()
                hold = db.execute(text(inventory)).one()
                assert (hold.refund_no, hold.next_step) == ("old", "manual_review")
                assert db.scalar(text("SELECT held_units FROM commerce_refunds")) == 1
                # A matching reservation alone could belong to an AI run.
                db.execute(text("UPDATE commerce_refunds SET benefit_units=1"))
                db.execute(
                    text(
                        "INSERT INTO ai_wallet_buckets (id,user_id,grant_key,scope,available,reserved,expires_at) VALUES (1,1,'commerce:old','general',0,1,'2020-01-01')"
                    )
                )
                assert db.execute(text(inventory)).one().next_step == "manual_review"
                db.execute(
                    text(
                        "INSERT INTO ai_wallet_events (bucket_id,actor_id,kind,available_delta,reserved_delta,created_at) VALUES (1,1,'refund_hold',-1,1,'2019-01-01')"
                    )
                )
                assert db.execute(text(inventory)).one().next_step == "verify_original_receipt"
                assert db.execute(
                    text("SELECT available,reserved FROM ai_wallet_buckets")
                ).one() == (0, 1)
    else:
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
        command.check(cfg)
        with engine.connect() as db:
            assert db.execute(text("PRAGMA foreign_key_check")).all() == []
            assert db.scalar(text("SELECT request_id FROM ai_conversation_branches")) == "original"
            assert (
                db.scalar(text("SELECT version_num FROM alembic_version"))
                == scripts.get_current_head()
            )
    engine.dispose()
