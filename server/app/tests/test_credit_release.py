"""A reservation outlives its credit batch without extending that batch."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from test_ai_isolated_wallet import balance, grant, wallet, wallet_database
from test_ai_platform_gateway import ADMIN, data, upstream
from test_commerce_reservations import approve, buy, request
from test_purchased_credits import create_pack, fulfill, order_pack

from app.models import CommercePayment, CommerceRefund, User
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.schemas.ai import AIPlatformChatInput
from app.services import ai_wallet, commerce
from app.services import payment_adapters as pa
from app.time import utcnow


def legacy_payment(client, deadline):
    admin, buyer, no = buy(client, "credits")
    with client.app.state.session_factory.begin() as db:
        payment = db.scalars(select(CommercePayment)).one()
        payment.provider = "wechat"
        payment.provider_trade_no = "fixture"
        bucket = db.scalars(select(AIWalletBucket)).one()
        bucket.expires_at = deadline
    return admin, buyer, no


@pytest.mark.parametrize(
    "offset,outcome", [(-1, "failed"), (0, "failed"), (1, "failed"), (1, "success")]
)
def test_refund_thaw_respects_original_deadline(client, monkeypatch, offset, outcome):
    deadline = utcnow() + timedelta(days=1)
    admin, buyer, no = legacy_payment(client, deadline)
    sessions = client.app.state.session_factory
    refund = data(request(client, buyer, no, amount_cents=300, benefit_units=3000))["refund_no"]

    def result(status):
        return pa.RefundResult("wechat", refund, "remote1", status, 300, {})

    adapter = SimpleNamespace(
        create_refund=lambda *args: result("processing"), query_refund=lambda *args: result(outcome)
    )
    monkeypatch.setattr(pa, "adapter_for", lambda *args: adapter)
    assert data(approve(client, admin, refund, benefit_units=3000))["held_units"] == 3000
    now = deadline + timedelta(microseconds=offset)
    monkeypatch.setattr(commerce, "utcnow", lambda: now)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: now)
    ai_wallet.sweep_expired(sessions)
    path = f"/api/v1/admin/commerce/refunds/{refund}/sync"
    assert data(client.post(path, headers=admin))["status"] == outcome
    if outcome == "failed":
        assert data(client.post(path, headers=admin))["held_units"] == 0
    with sessions() as db:
        bucket = db.scalars(select(AIWalletBucket)).one()
        expected = 10000 if offset < 0 else 0
        assert (bucket.available, bucket.reserved) == (expected, 0)
        assert db.scalars(select(CommerceRefund)).one().held_units == 0
        ledger = db.scalars(select(AIWalletEvent)).all()
        assert sum(e.available_delta for e in ledger) == expected
        assert sum(e.reserved_delta for e in ledger) == 0
        release = [e for e in ledger if e.reserved_delta < 0]
        expected_kind = (
            "refund" if outcome == "success" else "expire" if offset >= 0 else "refund_free"
        )
        assert [(e.kind, e.reserved_delta) for e in release] == [(expected_kind, -3000)]
    ai_wallet.sweep_expired(sessions)
    with sessions() as db:
        assert db.scalars(select(AIWalletBucket)).one().available == expected


def test_no_new_hold_on_expired_unswept_credit(client, monkeypatch):
    now = utcnow()
    admin, buyer, no = legacy_payment(client, now)
    monkeypatch.setattr(commerce, "utcnow", lambda: now)
    preview = data(client.get(f"/api/v1/commerce/orders/{no}/refund-preview", headers=buyer))
    assert preview["available_units"] == 0
    refund = data(request(client, buyer, no))["refund_no"]
    adapter = SimpleNamespace(create_refund=lambda *args: pytest.fail("no provider call"))
    monkeypatch.setattr(pa, "adapter_for", lambda *args: adapter)
    assert approve(client, admin, refund).status_code == 409
    with client.app.state.session_factory() as db:
        assert db.scalars(select(AIWalletBucket)).one().reserved == 0
        assert db.scalars(select(CommerceRefund)).one().status == "requested"


@pytest.mark.parametrize("reason", [None, "canceled", "usage_unverified", "expired"])
def test_mixed_reservation_only_returns_valid_credit(wallet, monkeypatch, reason):
    client, admin, _, _, uid, model_id, sessions = wallet
    create_pack(wallet)
    fulfill(wallet, order_pack(wallet))
    deadline = utcnow() + timedelta(seconds=30)
    gift = grant(wallet, 40, "gift", expires_at=deadline.isoformat() + "Z")["bucket_id"]
    with sessions() as db:
        db.info["settings"] = client.app.state.settings
        run, _, _ = ai_wallet.begin_run(
            db,
            db.get(User, uid),
            AIPlatformChatInput(model_id=model_id, content="ok"),
            "cross-expiry",
        )
        run_id, maximum = run.id, run.quoted_max
        assert run.allocation[0] == {"bucket_id": gift, "units": 40}
        assert maximum > 40
        end = run.expires_at if reason == "expired" else deadline
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: end)
    if reason == "expired":
        ai_wallet.sweep_expired(sessions)
    else:
        with sessions() as db:
            ai_wallet.finish(
                db,
                uid,
                run_id,
                reason=reason,
                result=None if reason else ("answer", 5, 8, False, None),
            )
    with sessions() as db:
        ai_wallet.finish(db, uid, run_id, reason="canceled")
    ai_wallet.sweep_expired(sessions)
    spent = 0 if reason else 13
    assert balance(wallet)["available"] == 500
    assert balance(wallet)["reserved"] == 0
    with sessions() as db:
        bucket = db.get(AIWalletBucket, gift)
        assert (bucket.available, bucket.reserved) == (0, 0)
        rows = db.scalars(select(AIWalletEvent).where(AIWalletEvent.run_id == run_id)).all()
        assert sum(e.reserved_delta for e in rows) == 0
        assert [(e.available_delta, e.reserved_delta) for e in rows if e.kind == "expire"] == [
            (0, spent - 40)
        ]
        assert [e.available_delta for e in rows if e.kind == "release"] == [maximum - 40]
    report = data(client.get(f"{ADMIN}/wallet/reconciliation/runs/{run_id}", headers=admin))
    assert report["consistent"]
    assert report["ledger_expired_units"] == 40 - spent
    assert report["ledger_released_units"] == maximum - 40
    assert report["ledger_debited_units"] == spent

    # A balanced reservation alone must not hide an erroneous credit on expiry.
    with sessions.begin() as db:
        expired = db.scalars(
            select(AIWalletEvent).where(
                AIWalletEvent.kind == "expire", AIWalletEvent.run_id == run_id
            )
        ).one()
        expired.available_delta = 40 - spent
    with sessions() as db:
        assert not ai_wallet.reconcile_run(db, run_id)["consistent"]
