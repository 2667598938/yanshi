"""期限按实际发放批次回读，不根据当前商品推算。"""

from datetime import timedelta

from sqlalchemy import select
from test_ai_isolated_wallet import balance, grant, wallet, wallet_database
from test_ai_platform_gateway import ADMIN, data, upstream
from test_purchased_credits import PACK, create_pack, fulfill, order_pack

from app.models.ai import AIWalletBucket
from app.models.operations import CommerceManualOrder
from app.serializers import iso
from app.services import ai_wallet
from app.tests.test_checkout import ADMIN as STORE
from app.tests.test_checkout import BASE
from app.time import utcnow


def test_gift_quote_version_and_actual_deadline_on_both_sides(wallet):
    client, admin, member, other, uid, _, sessions = wallet
    item = create_pack(wallet)
    updated = data(
        client.patch(STORE + "products/study-pack", headers=admin, json={"token_valid_days": 3})
    )
    request = {
        "request_id": "00000000-0000-4000-8000-000000000001",
        "sku": PACK["sku"],
        "user_id": uid,
        "expected_version": item["version"],
    }
    endpoint = STORE + "manual-orders/gift"
    assert client.post(endpoint, headers=admin, json=request).status_code == 409
    with sessions() as db:
        assert db.scalar(select(CommerceManualOrder)) is None
        assert db.scalar(select(AIWalletBucket)) is None
    denied = data(
        client.get(endpoint + "/" + request["request_id"], headers=admin, params={"user_id": uid})
    )
    assert denied["status"] == "not_issued" and denied["reason"] == "version_changed"
    assert denied["order_no"] is None and denied["expected_version"] == item["version"]
    request["expected_version"] = updated["version"]
    assert client.post(endpoint, headers=admin, json=request).status_code == 409
    # A changed product requires a separate authorization, never reuse the rejected UUID.
    request["request_id"] = "00000000-0000-4000-8000-000000000002"
    gift = data(client.post(endpoint, headers=admin, json=request))
    no = gift["order_no"]
    assert gift["created_at"].endswith("Z") and gift["fulfilled_at"].endswith("Z")
    with sessions() as db:
        bucket = db.scalars(select(AIWalletBucket)).one()
        assert bucket.grant_key == "manual:" + no
        deadline = iso(bucket.expires_at)
    assert gift["token_expires_at"] == deadline
    data(client.patch(STORE + "products/study-pack", headers=admin, json={"token_valid_days": 1}))
    for prefix, auth in ((BASE, member), (STORE, admin)):
        path = prefix + "manual-orders"
        row = data(client.get(path + "/" + no, headers=auth))
        assert row["token_expires_at"] == deadline
        assert row["product"]["token_valid_days"] == 3
        assert data(client.get(path, headers=auth))[0]["token_expires_at"] == deadline
    assert data(client.get(BASE + "manual-orders", headers=other)) == []
    with sessions.begin() as db:
        db.scalars(select(AIWalletBucket)).one().grant_key = "unverified-legacy"
    legacy = data(client.get(BASE + "manual-orders/" + no, headers=member))
    assert legacy["token_expires_at"] is None


def test_expiry_summary_matches_usable_scope_and_ignores_expired_unswept_credits(
    wallet, monkeypatch
):
    client, admin, _, _, uid, _, sessions = wallet
    create_pack(wallet)
    fulfill(wallet, order_pack(wallet))
    first = utcnow() + timedelta(hours=1)
    later = first + timedelta(days=1)
    grant(wallet, 75, "local", scope="local_only", expires_at=iso(first - timedelta(minutes=5)))
    for key, units in (("gift-a", 100), ("gift-b", 20)):
        grant(wallet, units, key, expires_at=iso(first))
    grant(wallet, 60, "gift-c", expires_at=iso(later))
    account = balance(wallet)
    assert account["available"] == 680
    assert account["next_expiry"] == {"available": 120, "expires_at": iso(first)}
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: first)
    assert balance(wallet)["available"] == 560
    assert balance(wallet)["next_expiry"] == {"available": 60, "expires_at": iso(later)}
    route = ADMIN + "/wallet/reconciliation"
    rows = data(client.get(route, headers=admin, params={"user_id": uid}))["items"]
    assert [row["expires_at"] for row in rows] == [
        None,
        iso(first - timedelta(minutes=5)),
        iso(first),
        iso(first),
        iso(later),
    ]
    assert [row["expired"] for row in rows] == [False, True, True, True, False]
    assert all(row["consistent"] for row in rows)
    assert all("grant_key" not in row for row in rows)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: later)
    ai_wallet.sweep_expired(sessions)
    assert balance(wallet)["available"] == 500
    assert balance(wallet)["next_expiry"] is None
    # An uncertain response may be retried after expiry. Retrying the same
    # grant returns its existing ID without adding a replacement batch.
    grant(wallet, 100, "gift-a", expires_at=iso(first))
    assert balance(wallet)["available"] == 500
    with sessions() as db:
        assert len(db.scalars(select(AIWalletBucket)).all()) == 5


def test_gift_receipt_concurrency_and_rollback(wallet, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import uuid4

    import pytest

    from app.models.operations import CommerceManualLedger, GiftReceipt
    from app.models.system import Audit
    from app.routers import operations

    client, admin, _, _, uid, _, sessions = wallet
    from app.models import User

    with sessions() as db:
        other_id = db.scalar(select(User.id).where(User.email == "wallet-other@example.com"))
    product = create_pack(wallet)
    path = STORE + "manual-orders/gift"
    body = dict(
        user_id=uid, sku=PACK["sku"], request_id=str(uuid4()), expected_version=product["version"]
    )

    def fail(*args, **kwargs):
        raise RuntimeError("audit unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(operations, "audit", fail)
        with pytest.raises(RuntimeError, match="audit unavailable"):
            client.post(path, headers=admin, json=body)
    with sessions() as db:
        for model in (GiftReceipt, CommerceManualOrder, CommerceManualLedger, AIWalletBucket):
            assert db.scalar(select(model)) is None

    barrier = Barrier(2)

    def submit(_):
        barrier.wait(timeout=10)
        return data(client.post(path, headers=admin, json=body))["order_no"]

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(submit, range(2))
    assert first == second
    assert data(client.post(path, headers=admin, json=body))["order_no"] == first
    for change in (
        dict(note="不同"),
        dict(user_id=other_id),
        dict(expected_version=product["version"] + 1),
    ):
        assert client.post(path, headers=admin, json=body | change).status_code == 409
    with sessions() as db:
        for model in (GiftReceipt, CommerceManualOrder, CommerceManualLedger, AIWalletBucket):
            db.scalars(select(model)).one()
        audit = db.scalars(select(Audit).where(Audit.action == "admin.commerce.manual.gift")).one()
        assert audit.actor_id and audit.user_id == uid and audit.detail == first
    body["request_id"] = str(uuid4())
    assert data(client.post(path, headers=admin, json=body))["order_no"] != first
