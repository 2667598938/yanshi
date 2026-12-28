"""A processing channel refund must remain settleable without removing benefits early."""

from datetime import timedelta

import pytest

from app.errors import ApiError
from app.models import CommerceLedger, CommerceOrder, CommerceRefund
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.modules.ai.services import ai_wallet
from app.modules.commerce.services import payment_adapters
from app.tests.test_commerce import h, member
from app.tests.test_group_v1 import headers
from app.tests.test_refund_integrity import ADMIN, approve, payment, race, submit
from app.time import utcnow


def token_purchase(client):
    admin = headers(client)
    buyer = h(member(client, admin)["access_token"])
    assert (
        client.put(
            "/api/v1/admin/commerce/config", headers=admin, json={"payment_mode": "sandbox"}
        ).status_code
        == 200
    )
    sku = dict(
        sku="token_test",
        kind="token",
        title="测试额度",
        price_cents=1000,
        token_units=100000,
        token_valid_days=30,
    )
    result = client.post("/api/v1/admin/commerce/products", headers=admin, json=sku)
    assert result.status_code == 200
    orders = "/api/v1/commerce/orders"
    body = {"sku": sku["sku"], "idempotency_key": "hold-probe"}
    no = client.post(orders, headers=buyer, json=body).json()["data"]["order_no"]
    assert client.post(f"{orders}/{no}/sandbox-pay", headers=buyer).status_code == 200
    factory = client.app.state.session_factory
    return admin, buyer, no, factory


def test_explicit_partial_reversal(client):
    admin, buyer, no, factory = token_purchase(client)
    number = submit(
        client, buyer, dict(order_no=no, reason="部分冲正", amount_cents=300, benefit_units=24000)
    )
    assert approve(client, admin, number).status_code == 409

    def confirm(units):
        return client.post(
            ADMIN + number + "/review",
            headers=admin,
            json={"decision": "approve", "benefit_units": units},
        )

    assert confirm(25000).status_code == 409
    result = confirm(24000)
    assert result.status_code == 200, result.text
    assert confirm(24000).status_code == 409
    with factory() as db:
        order = db.query(CommerceOrder).one()
        assert (order.status, order.refunded_cents) == ("partially_refunded", 300)
        assert payment(db).amount_cents == 1000
        assert (
            db.query(AIWalletBucket).filter_by(grant_key="commerce:" + no).one().available == 76000
        )
        assert db.query(AIWalletEvent).filter_by(kind="refund").one().available_delta == -24000
        debits = db.query(CommerceLedger).filter_by(direction="debit")
        assert {(r.account, r.amount_cents, r.units) for r in debits} == {
            ("cash", 300, 0),
            ("token", 300, 24000),
        }

    invalid = client.post(
        "/api/v1/commerce/refunds",
        headers=buyer,
        json=dict(order_no=no, reason="尾款错额", amount_cents=700, benefit_units=75999),
    )
    assert invalid.status_code == 409
    number = submit(
        client, buyer, dict(order_no=no, reason="结清原单", amount_cents=700, benefit_units=76000)
    )
    with factory.begin() as db:
        db.query(CommerceLedger).filter_by(direction="debit", account="token").one().units += 1
    assert confirm(76000).status_code == 409
    with factory.begin() as db:
        db.query(CommerceLedger).filter_by(direction="debit", account="token").one().units -= 1
    result = confirm(76000)
    assert result.status_code == 200, result.text
    with factory() as db:
        order = db.query(CommerceOrder).one()
        assert (order.status, order.refunded_cents) == ("refunded", 1000)
        assert db.query(AIWalletBucket).filter_by(grant_key="commerce:" + no).one().available == 0


def test_partial_cannot_restore_expired_credit(client):
    admin, buyer, no, factory = token_purchase(client)
    number = submit(
        client, buyer, dict(order_no=no, reason="到期前申请", amount_cents=300, benefit_units=24000)
    )
    with factory.begin() as db:
        bucket = db.query(AIWalletBucket).filter_by(grant_key="commerce:" + no).one()
        bucket.expires_at = utcnow() - timedelta(seconds=1)
        uid, bid = bucket.user_id, bucket.id
    for _ in range(2):
        res = client.post(
            ADMIN + number + "/review",
            headers=admin,
            json={"decision": "approve", "benefit_units": 24000},
        )
        assert res.status_code == 409
        ai_wallet.sweep_expired(factory)
    with factory() as db:
        assert db.get(AIWalletBucket, bid).available == 0
        assert db.query(AIWalletEvent).filter_by(bucket_id=bid, kind="expire").count() == 1
        assert db.query(CommerceOrder).one().refunded_cents == 0
        assert ai_wallet.balance(db, uid)["available"] == 0


def processing(client, monkeypatch, statuses):
    admin, buyer, no, factory = token_purchase(client)
    with factory.begin() as db:
        payment(db).provider = "wechat"
        uid = db.query(CommerceOrder).one().user_id
    number = submit(client, buyer, dict(order_no=no, reason="未使用申请退款"))
    with factory() as db:
        assert ai_wallet.balance(db, uid)["available"] == 100000

    class Stub:
        def create_refund(self, order_no, refund_no, amount, total, reason):
            assert (order_no, refund_no, amount, total) == (no, number, 1000, 1000)
            return payment_adapters.RefundResult("wechat", number, "x1", "processing", 1000, {})

        def query_refund(self, key):
            assert key == number
            status = statuses.pop(0)
            if status == "timeout":
                raise payment_adapters.PaymentError("timeout")
            amount = 999 if status == "mismatch" else 1000
            return payment_adapters.RefundResult(
                "wechat", number, "x1", "success" if amount == 999 else status, amount, {}
            )

    monkeypatch.setattr(payment_adapters, "adapter_for", lambda *_: Stub())
    assert approve(client, admin, number).json()["data"]["status"] == "processing"
    return uid, ADMIN + number + "/sync", admin


def test_processing_prevents_double_spend_and_settles_once(client, monkeypatch):
    uid, url, admin = processing(client, monkeypatch, ["timeout", "mismatch", "success"])
    factory = client.app.state.session_factory
    with factory() as db:
        ai_wallet.lock_wallet(db, uid)
        with pytest.raises(ApiError) as error:
            ai_wallet._reserve(db, uid, None, 1, utcnow())
        assert error.value.status == 402
    with factory() as db:
        other = ai_wallet.grant(db, uid, 1, "another", 20, utcnow() + timedelta(days=90))
        ai_wallet.grant(
            db,
            1,
            1,
            db.query(AIWalletBucket)
            .filter_by(user_id=uid)
            .order_by(AIWalletBucket.id)
            .first()
            .grant_key,
            30,
            utcnow() + timedelta(days=1),
        )
    for expected in (503, 502):
        assert client.post(url, headers=admin).status_code == expected
        with factory() as db:
            assert db.query(CommerceRefund).one().status == "processing"
            assert not db.query(CommerceLedger).filter_by(direction="debit").count()
            assert ai_wallet.balance(db, 1)["available"] == 30
            balance = ai_wallet.balance(db, uid)
            assert (balance["available"], balance["refund_pending"], balance["reserved"]) == (
                20,
                100000,
                0,
            )
            ai_wallet.lock_wallet(db, uid)
            assert ai_wallet._reserve(db, uid, None, 1, utcnow()) == [
                {"bucket_id": other, "units": 1}
            ]
            db.rollback()
    results = race(lambda: client.post(url, headers=admin))
    assert sorted(r.status_code for r in results) == [200, 409]
    with factory() as db:
        assert db.query(CommerceOrder).one().status == "refunded"
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2
        assert db.query(AIWalletEvent).filter_by(kind="refund").count() == 1
        assert ai_wallet.balance(db, uid)["available"] == 20
        assert ai_wallet.balance(db, uid)["refund_pending"] == 0
        assert all(
            row["consistent"] for row in ai_wallet.reconcile_buckets(db, uid, 0, 10)["items"]
        )


@pytest.mark.parametrize("status,expired", [("success", True), ("failed", True), ("failed", False)])
def test_expiry_respects_pending_refund(client, monkeypatch, status, expired):
    uid, url, admin = processing(client, monkeypatch, [status])
    factory = client.app.state.session_factory
    if expired:
        with factory.begin() as db:
            db.query(AIWalletBucket).one().expires_at = utcnow() - timedelta(hours=1)
    ai_wallet.sweep_expired(factory)
    with factory() as db:
        assert db.query(AIWalletBucket).one().available == 100000
        assert ai_wallet.balance(db, uid)["refund_pending"] == 100000
        assert db.query(AIWalletEvent).count() == 1
    assert client.post(url, headers=admin).json()["data"]["status"] == status
    ai_wallet.sweep_expired(factory)
    with factory() as db:
        balance = ai_wallet.balance(db, uid)
        assert balance["available"] == (0 if expired else 100000)
        assert balance["refund_pending"] == 0
        assert db.query(AIWalletEvent).filter_by(kind="expire").count() == int(
            expired and status == "failed"
        )
        assert db.query(AIWalletEvent).filter_by(kind="refund").count() == int(status == "success")
        assert ai_wallet.reconcile_buckets(db, uid, 0, 10)["items"][0]["consistent"]


def test_other_actor_cannot_balance_wallet_history(client, monkeypatch):
    uid, url, admin = processing(client, monkeypatch, ["success"])
    with client.app.state.session_factory.begin() as db:
        bucket = db.query(AIWalletBucket).filter_by(user_id=uid).one()
        for kind, value in (("reserve", -10), ("release", 10)):
            db.add(
                AIWalletEvent(
                    bucket_id=bucket.id,
                    actor_id=1,
                    kind=kind,
                    available_delta=value,
                    reserved_delta=-value,
                )
            )
    result = client.post(url, headers=admin).json()["data"]
    assert result["benefit_reconciliation_pending"]
    with client.app.state.session_factory() as db:
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0
        assert db.query(AIWalletBucket).filter_by(user_id=uid).one().available == 100000


@pytest.mark.parametrize("drift", ["missing", "pair", "other", "zero", "string"])
def test_refund_checks_original_run_allocation(client, monkeypatch, drift):
    """订单桶有过配额分配时，即使余额和净流水相等也要能逐笔还原。"""
    from app.models.ai import AIPlatformConnection, AIPlatformModel, AIWalletRun

    uid, url, admin = processing(client, monkeypatch, ["success"])
    factory = client.app.state.session_factory
    with factory.begin() as db:
        original = db.query(AIWalletBucket).one()
        target = original.id
        if drift == "other":
            target = ai_wallet.stage_grant(
                db, uid, 1, "unrelated", 20, utcnow() + timedelta(days=1)
            )
        db.add(
            AIPlatformConnection(
                id="c",
                name="合成",
                protocol="openai_compatible",
                base_url="https://test.invalid",
                key_cipher="unused",
                enabled=False,
            )
        )
        db.flush()
        db.add(AIPlatformModel(id="m", connection_id="c", provider_model_id="test", name="合成"))
        db.flush()
        db.add(
            AIWalletRun(
                id="r",
                user_id=uid,
                model_id="m",
                request_key="test",
                request_hash="0" * 64,
                policy={},
                allocation=[
                    {"bucket_id": target, "units": {"zero": 0, "string": "10"}.get(drift, 10)}
                ],
                quoted_max=10,
                state="failed",
                expires_at=utcnow(),
                finished_at=utcnow(),
            )
        )
        db.flush()
        if drift == "pair":
            for kind, value in (("reserve", -9), ("release", 9)):
                db.add(
                    AIWalletEvent(
                        bucket_id=target,
                        run_id="r",
                        actor_id=uid,
                        kind=kind,
                        available_delta=value,
                        reserved_delta=-value,
                    )
                )
    with factory() as db:
        assert not ai_wallet.reconcile_buckets(db, uid, target - 1, 1)["items"][0]["consistent"]
    result = client.post(url, headers=admin).json()["data"]
    held = drift != "other"
    assert result["benefit_reconciliation_pending"] is held
    with factory() as db:
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == (0 if held else 2)
        assert ai_wallet.balance(db, uid)["refund_pending"] == (100000 if held else 0)
    if held:
        assert client.post(url, headers=admin).status_code == 409


@pytest.mark.parametrize("swept", [False, True])
def test_late_success_without_active_hold_cannot_debit_expired_credit(client, monkeypatch, swept):
    uid, url, admin = processing(client, monkeypatch, ["failed", "success"])
    sessions = client.app.state.session_factory
    assert client.post(url, headers=admin).json()["data"]["status"] == "failed"
    with sessions.begin() as db:
        db.query(AIWalletBucket).one().expires_at = utcnow() - timedelta(seconds=1)
    if swept:
        ai_wallet.sweep_expired(sessions)
    result = client.post(url, headers=admin).json()["data"]
    assert result["benefit_reconciliation_pending"]
    # A new sync of the same difference is not proof of the previous hold.
    assert client.post(url, headers=admin).status_code == 409
    ai_wallet.sweep_expired(sessions)
    with sessions() as db:
        assert ai_wallet.balance(db, uid)["available"] == 0
        assert db.query(CommerceRefund).one().held_units == 0
        assert db.query(AIWalletEvent).filter_by(kind="refund").count() == 0
        assert db.query(AIWalletEvent).filter_by(kind="expire").count() == 1
        assert ai_wallet.reconcile_buckets(db, uid, 0, 10)["items"][0]["consistent"]


def test_manual_grant_requires_a_deadline(client):
    with client.app.state.session_factory.begin() as db:
        with pytest.raises(ApiError) as exc:
            ai_wallet.stage_grant(db, 1, 1, "open-ended-gift", 100, None)
        assert exc.value.code == 40022
        assert db.query(AIWalletBucket).count() == 0
