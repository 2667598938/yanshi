"""P05 · 额度来源不混用，原流水不一致时阻断自动退款。仅合成订单。"""

from datetime import timedelta

import pytest

from app.models import CommerceLedger, CommerceRefund
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.modules.ai.services import ai_wallet
from app.tests.test_commerce import h, member
from app.tests.test_group_v1 import headers
from app.tests.test_operations import setup_contact
from app.tests.test_refund_integrity import approve, submit
from app.time import utcnow

GRANTS = "/api/v1/admin/ai/wallet/grants"


def test_admin_grant_cannot_claim_order_or_campaign_key(client):
    admin = headers(client)
    uid = member(client, admin)["user"]["id"]
    client.app.state.settings.ai_isolated_wallet_enabled = True
    body = {
        "user_id": uid,
        "expires_at": (utcnow() + timedelta(days=3)).isoformat() + "Z",
        "units": 100,
    }
    for key in ("commerce:a", "manual:b", "coupon:123", "campaign:1:c"):
        assert (
            client.post(GRANTS, headers=admin, json={**body, "grant_key": key}).status_code == 400
        )
    for _ in range(2):
        assert client.post(GRANTS, headers=admin, json={**body, "grant_key": "bonus:1"}).is_success
    with client.app.state.session_factory() as db:
        assert db.query(AIWalletBucket).one().available == 100
        assert db.query(AIWalletEvent).count() == 1


@pytest.mark.parametrize("manual", [False, True])
@pytest.mark.parametrize("issue", ["collision", "ledger", "clean"])
def test_payment_reconciles_only_own_bucket(client, manual, issue):
    admin = headers(client)
    learner = member(client, admin)
    buyer = h(learner["access_token"])
    uid = learner["user"]["id"]
    if manual:
        setup_contact(client, admin)
    else:
        assert client.put(
            "/api/v1/admin/commerce/config", headers=admin, json={"payment_mode": "sandbox"}
        ).is_success
    sku = dict(
        sku="wallet_original",
        kind="token",
        title="合成额度",
        price_cents=1000,
        token_units=100000,
        token_valid_days=30,
    )
    assert client.post("/api/v1/admin/commerce/products", headers=admin, json=sku).is_success
    path = "/api/v1/commerce/" + ("manual-orders" if manual else "orders")
    order = client.post(
        path, headers=buyer, json={"sku": sku["sku"], "idempotency_key": "order-001"}
    ).json()["data"]
    no = order["order_no"]
    transition = f"/api/v1/admin/commerce/manual-orders/{no}/transition"
    key = ("manual:" if manual else "commerce:") + no
    factory = client.app.state.session_factory
    if manual:
        assert client.post(
            transition, headers=admin, json={"action": "confirm", "note": "合成订单确认"}
        ).is_success
    if issue == "collision":
        with factory() as db:
            ai_wallet.grant(db, uid, 1, key, 100000, utcnow() + timedelta(days=5))
    paid = (
        client.post(transition, headers=admin, json={"action": "fulfill", "note": "合成订单履约"})
        if manual
        else client.post(f"{path}/{no}/sandbox-pay", headers=buyer)
    )
    if issue == "collision":
        assert paid.status_code == 409
        with factory() as db:
            assert db.query(AIWalletBucket).filter_by(grant_key=key).one().available == 100000
            assert db.query(AIWalletEvent).count() == 1
        return
    assert paid.is_success
    with factory.begin() as db:
        bucket = db.query(AIWalletBucket).filter_by(grant_key=key).one()
        if issue == "ledger":
            db.query(AIWalletEvent).filter_by(
                bucket_id=bucket.id, kind="grant"
            ).one().available_delta -= 1
    for k in range(3):
        with factory() as db:
            ai_wallet.grant(db, uid, 1, "other:" + str(k), 100000, utcnow() + timedelta(days=k + 1))
    if manual:
        response = client.post(
            transition, headers=admin, json={"action": "refund", "note": "原单退回额度"}
        )
    else:
        number = submit(client, buyer, {"order_no": no, "reason": "原单退回额度"})
        response = approve(client, admin, number)
    assert response.status_code == (409 if issue == "ledger" else 200)
    with factory() as db:
        original = db.query(AIWalletBucket).filter_by(grant_key=key).one()
        assert original.available == (100000 if issue == "ledger" else 0)
        assert db.query(AIWalletEvent).filter_by(kind="refund").count() == int(issue == "clean")
        assert [
            r.available for r in db.query(AIWalletBucket).filter(AIWalletBucket.id != original.id)
        ] == [100000] * 3
        if not manual and issue == "ledger":
            assert db.query(CommerceRefund).one().status == "requested"
            assert not db.query(CommerceLedger).filter_by(direction="debit").count()
