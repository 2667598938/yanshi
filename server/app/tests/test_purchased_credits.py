"""COM-D04. Purchase terms are frozen at checkout, gifts remain time-limited."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import select
from test_ai_isolated_wallet import balance, events, grant, send, wallet, wallet_database
from test_ai_platform_gateway import data, upstream

from alembic import command
from app.models import CommerceOrder, User
from app.models.ai import AIWalletBucket, AIWalletEvent, AIWalletRun
from app.models.operations import CommerceManualOrder
from app.services import ai_wallet, segments
from app.tests.test_checkout import ADMIN, BASE
from app.tests.test_operations import manual_action
from app.time import utcnow

PACK = dict(sku="study-pack", kind="token", title="学习包", price_cents=500, token_units=500)


def create_pack(wallet, mode="sandbox"):
    client, admin, *_ = wallet
    data(client.put(ADMIN + "config", headers=admin, json={"payment_mode": mode}))
    return data(
        client.post(ADMIN + "products", headers=admin, json={**PACK, "token_valid_days": 7})
    )


def order_pack(wallet, manual=False):
    client, _, member, *_ = wallet
    path = BASE + ("manual-orders" if manual else "orders")
    payload = dict(sku=PACK["sku"], idempotency_key="study-pack-01")
    quote = data(client.post(BASE + "quotes", headers=member, json={"sku": PACK["sku"]}))
    payload["confirmation"] = quote["confirmation"]
    order = data(client.post(path, headers=member, json=payload))
    assert order["product"] == quote["product"]
    return order


def fulfill(wallet, order, manual=False):
    client, admin, member, *_ = wallet
    no = order["order_no"]
    if manual:
        for action in ("confirm", "fulfill", "fulfill"):
            data(
                client.post(
                    ADMIN + f"manual-orders/{no}/transition",
                    headers=admin,
                    json=manual_action(order, action),
                )
            )
    else:
        path = BASE + f"orders/{no}"
        data(client.post(path + "/pay", headers=member, json={"provider": "sandbox"}))
        data(client.post(path + "/sandbox-pay", headers=member))


@pytest.mark.parametrize("manual", [False, True])
def test_purchase_outlives_membership_and_gift_on_same_sku(wallet, monkeypatch, manual):
    client, admin, member, _, uid, _, sessions = wallet
    created = create_pack(wallet, "manual" if manual else "sandbox")
    assert created["token_valid_days"] is None and created["gift_valid_days"] == 7
    for endpoint in ("products", "my-products"):
        catalog = data(client.get(BASE + endpoint, headers=member))
        item = next(p for p in catalog["items"] if p["sku"] == PACK["sku"])
        assert item["token_valid_days"] is None and "gift_valid_days" not in item
    order = order_pack(wallet, manual)
    assert order["product"]["token_valid_days"] is None
    data(client.patch(ADMIN + "products/study-pack", headers=admin, json={"token_valid_days": 3}))
    fulfill(wallet, order, manual)
    gift = data(
        client.post(
            ADMIN + "manual-orders/gift",
            headers=admin,
            json={"user_id": uid, "sku": PACK["sku"], "note": "赠送"},
        )
    )
    assert gift["source"] == "gift" and gift["product"]["token_valid_days"] == 3
    with sessions.begin() as db:
        db.get(User, uid).vip_until = utcnow() - timedelta(days=1)
        bought, promo = db.scalars(select(AIWalletBucket).order_by(AIWalletBucket.id)).all()
        assert bought.expires_at is None
        assert timedelta(days=2) < promo.expires_at - utcnow() <= timedelta(days=3)
    assert balance(wallet)["available"] == 1000
    future = utcnow() + timedelta(days=4000)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: future)
    ai_wallet.sweep_expired(sessions)
    assert balance(wallet)["available"] == 500
    with sessions() as db:
        assert segments._facts(db)[1][uid] == 500
        assert [e.kind for e in db.scalars(select(AIWalletEvent).order_by(AIWalletEvent.id))] == [
            "grant",
            "grant",
            "expire",
        ]


def test_expiring_credits_first_and_unused_purchase_reservation_released(wallet):
    *_, sessions = wallet
    create_pack(wallet)
    fulfill(wallet, order_pack(wallet))
    late = grant(wallet, 5, "late", minutes=60)
    deadline = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()
    early = grant(wallet, 2, "early", expires_at=deadline)
    tied = grant(wallet, 1, "same-deadline", expires_at=deadline)
    result = events(send(wallet, "mixed-credit"))[-1]["receipt"]
    assert result["debited_units"] == 13
    assert events(send(wallet, "mixed-credit"))[-1]["receipt"] == result
    with sessions() as db:
        run = db.get(AIWalletRun, result["run_id"])
        purchased = db.scalar(select(AIWalletBucket).where(AIWalletBucket.expires_at.is_(None)))
        assert [entry["bucket_id"] for entry in run.allocation] == [
            early["bucket_id"],
            tied["bucket_id"],
            late["bucket_id"],
            purchased.id,
        ]
        assert purchased.available == 495 and purchased.reserved == 0
        ledger = db.scalars(select(AIWalletEvent).where(AIWalletEvent.run_id == run.id)).all()
        assert sum(e.available_delta for e in ledger) == -13
        assert sum(e.reserved_delta for e in ledger) == 0
    assert balance(wallet)["available"] == 495


@pytest.mark.parametrize("manual", [False, True])
@pytest.mark.parametrize("days", [21, None], ids=["explicit", "missing"])
def test_old_unfulfilled_order_keeps_its_original_deadline(wallet, manual, days):
    *_, sessions = wallet
    create_pack(wallet, "manual" if manual else "sandbox")
    order = order_pack(wallet, manual)
    model = CommerceManualOrder if manual else CommerceOrder
    with sessions.begin() as db:
        row = db.scalar(select(model).where(model.order_no == order["order_no"]))
        snapshot = dict(row.product_snapshot)
        if days is None:
            del snapshot["token_valid_days"]
        else:
            snapshot["token_valid_days"] = days
        row.product_snapshot = snapshot
    fulfill(wallet, order, manual)
    with sessions() as db:
        bucket = db.scalar(select(AIWalletBucket))
        expected = timedelta(days=days or 365)
        assert expected - timedelta(minutes=1) < bucket.expires_at - utcnow() <= expected


@pytest.mark.parametrize("manual", [False, True])
def test_migration_keeps_existing_grants_and_protects_pending_orders(wallet, monkeypatch, manual):
    client, _, _, _, uid, _, sessions = wallet
    create_pack(wallet, "manual" if manual else "sandbox")
    grant(wallet, 25)
    with sessions() as db:
        original = db.scalar(select(AIWalletBucket)).expires_at

    server = Path(__file__).resolve().parents[2]
    cfg = Config(str(server / "alembic.ini"))
    cfg.set_main_option("script_location", str(server / "alembic"))
    monkeypatch.setenv("DATABASE_URL", client.app.state.settings.database_url)
    command.stamp(cfg, "head")
    command.downgrade(cfg, "260d67ce1f81")
    command.upgrade(cfg, "head")
    command.check(cfg)
    with sessions() as db:
        assert db.scalar(select(AIWalletBucket)).expires_at == original
        assert db.scalar(select(AIWalletEvent)).available_delta == 25

    order = order_pack(wallet, manual)
    with pytest.raises(RuntimeError, match="购买订单"):
        command.downgrade(cfg, "260d67ce1f81")
    # SQLite may have committed earlier, empty revisions before the purchase guard.
    command.upgrade(cfg, "head")
    fulfill(wallet, order, manual)
    if manual:
        with pytest.raises(RuntimeError, match="已有人工收款凭证"):
            command.downgrade(cfg, "260d67ce1f81")
        # Exercise the older purchase guard independently of the new receipt guard.
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        from alembic.script import ScriptDirectory

        revision = ScriptDirectory.from_config(cfg).get_revision("b31a4d8e76c2")
        with (
            client.app.state.engine.connect() as conn,
            Operations.context(MigrationContext.configure(conn)),
            pytest.raises(RuntimeError, match="购买额度"),
        ):
            revision.module.downgrade()
    else:
        with pytest.raises(RuntimeError, match="购买额度"):
            command.downgrade(cfg, "260d67ce1f81")
    with sessions() as db:
        assert ai_wallet.balance(db, uid)["available"] == 525
