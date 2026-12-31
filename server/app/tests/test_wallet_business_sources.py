"""Synthetic source reconciliation including refunds and historical anomalies."""

from datetime import timedelta
from functools import partial

import pytest
from test_ai_isolated_wallet import events, send, wallet, wallet_database
from test_ai_platform_gateway import ADMIN, data, upstream
from test_commerce_reservations import approve, request
from test_marketing import create_campaign, publish
from test_purchased_credits import create_pack, fulfill, order_pack

from app.models import CommerceLedger, CommerceOrder, MarketingClaim, MarketingCoupon, User
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.serializers import iso
from app.time import utcnow


def report(wallet):
    client, admin, _, _, uid, _, _ = wallet
    rows = data(
        client.get(
            ADMIN + "/wallet/reconciliation",
            headers=admin,
            params={"user_id": uid, "sources": True},
        )
    )["items"]
    assert len(rows) == 1 and rows[0]["consistent"] is True
    return rows[0]


@pytest.mark.parametrize("manual", [False, True])
def test_order_source_survives_refund_but_needs_original_fulfillment(wallet, manual):
    client, admin, member, _, _, _, sessions = wallet
    create_pack(wallet, "manual" if manual else "sandbox")
    order = order_pack(wallet, manual)
    no = order["order_no"]
    fulfill(wallet, order, manual)
    assert report(wallet)["source_complete"]
    if manual:
        model, ledger = CommerceManualOrder, CommerceManualLedger
        path = f"/api/v1/admin/commerce/manual-orders/{no}/transition"
        refund = partial(client.post, path, headers=admin, json={"action": "refund"})
    else:
        model, ledger = CommerceOrder, CommerceLedger
        first = data(request(client, member, no, amount_cents=100, benefit_units=100))
        data(approve(client, admin, first["refund_no"], benefit_units=100))
        assert report(wallet)["source_complete"]
        last = data(request(client, member, no))
        refund = partial(approve, client, admin, last["refund_no"])

    with sessions.begin() as db:
        credit = db.query(ledger).filter_by(account="token", direction="credit").one()
        granted = credit.units
        credit.units -= 1
    assert not report(wallet)["source_complete"]
    assert refund().status_code == 409
    with sessions.begin() as db:
        db.query(ledger).filter_by(account="token", direction="credit").one().units = granted
    data(refund())
    assert report(wallet)["source_complete"]
    with sessions.begin() as db:
        row = db.query(model).one()
        assert row.status == "refunded"
        row.status = "closed"
    assert not report(wallet)["source_complete"]
    with sessions.begin() as db:
        row = db.query(model).one()
        row.status = "refunded"
        row.fulfilled_at = None
    assert not report(wallet)["source_complete"]
    with sessions.begin() as db:
        row = db.query(model).one()
        row.fulfilled_at = utcnow()
        row.product_snapshot = ["invalid"]
    assert not report(wallet)["source_complete"]


@pytest.mark.parametrize("coupon", [False, True])
def test_campaign_source_and_coupon_redemption_are_bound_to_original_claim(wallet, coupon):
    client, admin, member, _, _, _, sessions = wallet
    config = (
        dict(reward_type="coupon", reward_value={"kind": "token_units", "units": 100})
        if coupon
        else {}
    )
    cid = create_campaign(client, admin, **config)["id"]
    publish(client, admin, cid)
    claim = data(
        client.post(
            f"/api/v1/marketing/campaigns/{cid}/claim",
            headers=member,
            json={"idempotency_key": "wallet-source-475"},
        )
    )
    if coupon:
        path = f"/api/v1/marketing/coupons/{claim['coupon']['code']}/redeem"
        with sessions.begin() as db:
            row = db.query(MarketingCoupon).one()
            value = row.value
            row.value = []
        assert client.post(path, headers=member).status_code == 409
        with sessions.begin() as db:
            assert db.query(AIWalletBucket).count() == 0
            row = db.query(MarketingCoupon).one()
            assert row.status == "active"
            row.value = value
        data(client.post(path, headers=member))
    result = report(wallet)
    assert result["source"] == ("coupon" if coupon else "campaign")
    assert result["source_complete"]
    if coupon:
        with sessions.begin() as db:
            db.query(MarketingCoupon).one().status = "active"
        assert not report(wallet)["source_complete"]
        with sessions.begin() as db:
            db.query(MarketingCoupon).one().status = "used"
    with sessions.begin() as db:
        row = db.query(MarketingClaim).one()
        uid = row.user_id
        row.user_id = db.query(User).filter_by(email="wallet-other@example.com").one().id
    assert not report(wallet)["source_complete"]
    with sessions.begin() as db:
        row = db.query(MarketingClaim).one()
        row.user_id = uid
        row.reward_snapshot = None
    assert not report(wallet)["source_complete"]


def test_recovery_isolated_by_admin_and_recipient_after_spend(wallet):
    client, admin, _, other, uid, _, sessions = wallet
    route = ADMIN + "/wallet/grants"
    with sessions.begin() as db:
        second = db.query(User).filter_by(email="wallet-other@example.com").one()
        second.role = "admin"
        second_id = second.id
    body = dict(
        user_id=uid, grant_key="owner", units=500, expires_at=iso(utcnow() + timedelta(days=1))
    )
    bid = data(client.post(route, headers=admin, json=body))["bucket_id"]
    assert events(send(wallet, "test-475"))[-1]["receipt"]["debited_units"] > 0
    params = {"user_id": uid}
    assert data(client.get(route + "/owner", headers=admin, params=params))["bucket_id"] == bid
    assert data(client.get(route, headers=other, params=params))["items"] == []
    assert client.get(route + "/owner", headers=other, params=params).status_code == 403
    assert client.post(route, headers=other, json=body).status_code == 403
    wrong_target = client.get(route + "/owner", headers=admin, params={"user_id": second_id})
    assert wrong_target.status_code == 404
    assert data(client.post(route, headers=admin, json=body))["bucket_id"] == bid
    with sessions() as db:
        assert db.query(AIWalletEvent).filter_by(kind="grant").count() == 1


@pytest.mark.parametrize("fault", ["future_actor", "early_expiry", "wrong_owner", "refund"])
def test_balanced_but_unattributed_grant_is_not_replayed(wallet, fault):
    client, admin, _, _, uid, _, sessions = wallet
    route = ADMIN + "/wallet/grants"
    body = dict(
        user_id=uid, grant_key="audit", units=100, expires_at=iso(utcnow() + timedelta(days=1))
    )
    bid = data(client.post(route, headers=admin, json=body))["bucket_id"]
    with sessions.begin() as db:
        grant = db.query(AIWalletEvent).one()
        if fault == "future_actor":
            grant.created_at = db.get(User, grant.actor_id).created_at - timedelta(seconds=1)
        else:
            bucket = db.get(AIWalletBucket, bid)
            bucket.available = 0
            db.add(
                AIWalletEvent(
                    bucket_id=bid,
                    actor_id=grant.actor_id if fault == "wrong_owner" else uid,
                    kind="refund" if fault == "refund" else "expire",
                    available_delta=-100,
                    reserved_delta=0,
                    created_at=bucket.expires_at if fault == "wrong_owner" else utcnow(),
                )
            )
    assert not report(wallet)["source_complete"]
    assert client.post(route, headers=admin, json=body).status_code == 409
    with sessions() as db:
        assert db.query(AIWalletEvent).filter_by(kind="grant").count() == 1
