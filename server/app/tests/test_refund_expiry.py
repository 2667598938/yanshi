"""Late refund results must not depend on the timing of wallet cleanup."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from test_ai_platform_gateway import data
from test_commerce_reservations import approve, buy, request
from test_credit_release import legacy_payment

from app.errors import ApiError
from app.models import CommerceLedger, CommerceOrder, CommercePaymentEvent, CommerceRefund
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.serializers import iso
from app.services import ai_wallet, commerce
from app.services import payment_adapters as pa
from app.time import utcnow


@pytest.mark.parametrize("sweep_first", [False, True])
def test_late_success_with_no_hold_never_spends_expired_units(client, monkeypatch, sweep_first):
    deadline = utcnow() + timedelta(hours=1)
    admin, buyer, no = legacy_payment(client, deadline)
    sessions = client.app.state.session_factory
    refund = data(request(client, buyer, no, amount_cents=300, benefit_units=3000))["refund_no"]

    def result(status):
        return pa.RefundResult("wechat", refund, "remote1", status, 300, {})

    adapter = SimpleNamespace(
        create_refund=lambda *args: result("processing"),
        query_refund=lambda *args: result("success"),
    )
    monkeypatch.setattr(pa, "adapter_for", lambda *args: adapter)
    assert data(approve(client, admin, refund, benefit_units=3000))["held_units"] == 3000
    monkeypatch.setattr(commerce, "utcnow", lambda: deadline)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: deadline)

    def notify(status):
        event = pa.RefundNotice(
            "notice-" + status, no, "fixture", 1000, refund, "remote1", 300, status
        )
        with sessions() as db:
            return commerce._receive_refund(db, adapter, "wechat", event)

    assert notify("failed")["received"]
    assert notify("failed")["received"]
    if sweep_first:
        ai_wallet.sweep_expired(sessions)
    for _ in range(2):
        with pytest.raises(ApiError, match="过期") as failure:
            notify("success")
        assert failure.value.status == 409
    sync = client.post(f"/api/v1/admin/commerce/refunds/{refund}/sync", headers=admin)
    assert sync.status_code == 409 and "过期" in sync.json()["message"]
    with sessions() as db:
        bucket = db.scalars(select(AIWalletBucket)).one()
        assert (bucket.available, bucket.reserved) == (0 if sweep_first else 7000, 0)
        assert ai_wallet.balance(db, bucket.user_id)["available"] == 0
        assert db.scalars(select(CommerceRefund)).one().status == "failed"
        assert db.scalars(select(CommerceOrder)).one().refunded_cents == 0
        assert db.scalar(select(CommerceLedger).where(CommerceLedger.direction == "debit")) is None
        assert (
            db.scalar(
                select(CommercePaymentEvent).where(
                    CommercePaymentEvent.event_id == "notice-success"
                )
            )
            is None
        )
        assert db.scalars(
            select(CommercePaymentEvent).where(CommercePaymentEvent.event_id == "notice-failed")
        ).one()
        assert (
            db.scalars(select(AIWalletEvent).where(AIWalletEvent.reserved_delta < 0)).one().kind
            == "expire"
        )
    ai_wallet.sweep_expired(sessions)
    with sessions() as db:
        bucket = db.scalars(select(AIWalletBucket)).one()
        assert (bucket.available, bucket.reserved) == (0, 0)
        assert sum(db.scalars(select(AIWalletEvent.available_delta))) == 0


@pytest.mark.parametrize("expired", [False, True])
def test_refund_deadline_follows_actual_purchase_batch(client, monkeypatch, expired):
    admin, buyer, no = buy(client, "credits")
    sessions = client.app.state.session_factory
    now = utcnow()
    monkeypatch.setattr(commerce, "utcnow", lambda: now)
    orders = "/api/v1/commerce/orders/" + no
    preview = orders + "/refund-preview"
    assert data(client.get(preview, headers=buyer))["credit"] == {
        "expires_at": None,
        "expired": False,
    }
    deadline = now if expired else now + timedelta(hours=1)
    with sessions.begin() as db:
        db.scalars(select(AIWalletBucket)).one().expires_at = deadline
    credit = {"expires_at": iso(deadline), "expired": expired}
    quote = data(client.get(preview, headers=buyer))
    assert quote["credit"] == credit
    assert quote["available_units"] == (0 if expired else 10000)
    assert client.get(preview, headers=admin).status_code == 404
    refund = data(request(client, buyer, no))["refund_no"]
    detail = data(client.get(orders, headers=buyer))
    assert detail["refunds"][0]["credit"] == credit
    assert all(detail[key].endswith("Z") for key in ("created_at", "paid_at", "fulfilled_at"))
    assert detail["refunds"][0]["created_at"].endswith("Z")
    assert detail["payments"][0]["created_at"].endswith("Z")
    admin_path = "/api/v1/admin/commerce/refunds"
    assert data(client.get(admin_path, headers=admin))[0]["credit"] == credit
    response = approve(client, admin, refund)
    if expired:
        assert response.status_code == 409
        with sessions() as db:
            assert db.scalars(select(CommerceRefund)).one().status == "requested"
    else:
        assert data(response)["credit"] == credit
        assert data(response)["status"] == "success"
        assert data(response)["reviewed_at"].endswith("Z")
        assert data(response)["completed_at"].endswith("Z")
    with sessions.begin() as db:
        db.scalars(select(AIWalletBucket)).one().grant_key = "unverified"
    assert data(client.get(orders, headers=buyer))["refunds"][0]["credit"] is None
    assert data(client.get(admin_path, headers=admin))[0]["credit"] is None


@pytest.mark.parametrize("fail_first", [False, True])
def test_success_notice_replay_preserves_the_original_debit(client, monkeypatch, fail_first):
    """A real hold may settle at expiry. A released hold needs valid units."""
    deadline = utcnow() + timedelta(hours=1)
    admin, buyer, no = legacy_payment(client, deadline)
    sessions = client.app.state.session_factory
    refund = data(request(client, buyer, no, amount_cents=300, benefit_units=3000))["refund_no"]
    adapter = SimpleNamespace(
        create_refund=lambda *args: pa.RefundResult(
            "wechat", refund, "remote1", "processing", 300, {}
        ),
    )
    monkeypatch.setattr(pa, "adapter_for", lambda *args: adapter)
    assert data(approve(client, admin, refund, benefit_units=3000))["held_units"] == 3000

    def notify(key, status):
        event = pa.RefundNotice(key, no, "fixture", 1000, refund, "remote1", 300, status)
        with sessions() as db:
            assert commerce._receive_refund(db, adapter, "wechat", event)["received"]

    if fail_first:
        notify("failed-first", "failed")
    at = deadline - timedelta(microseconds=1) if fail_first else deadline
    monkeypatch.setattr(commerce, "utcnow", lambda: at)
    notify("paid", "success")
    monkeypatch.setattr(commerce, "utcnow", lambda: deadline)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: deadline)
    ai_wallet.sweep_expired(sessions)
    notify("paid", "success")
    notify("paid-again", "success")
    notify("failed-late", "failed")
    with sessions() as db:
        bucket = db.scalars(select(AIWalletBucket)).one()
        assert (bucket.available, bucket.reserved) == (0, 0)
        assert db.scalars(select(CommerceRefund)).one().status == "success"
        assert db.scalars(select(CommerceOrder)).one().refunded_cents == 300
        event = db.scalars(select(AIWalletEvent).where(AIWalletEvent.kind == "refund")).one()
        assert (event.available_delta, event.reserved_delta) == (
            (-3000, 0) if fail_first else (0, -3000)
        )
        assert sum(db.scalars(select(AIWalletEvent.available_delta))) == 0
        assert sum(db.scalars(select(AIWalletEvent.reserved_delta))) == 0
