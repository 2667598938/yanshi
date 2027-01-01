"""A restored balance alone cannot prove a refundable manual purchase."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import select

from app.errors import ApiError
from app.models import Audit
from app.models.ai import (
    AIPlatformConnection,
    AIPlatformModel,
    AIWalletBucket,
    AIWalletEvent,
    AIWalletRun,
)
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.routers import operations
from app.tests.test_help import admin_headers
from app.tests.test_operations import h, member
from app.tests.test_order_coupons import discount_coupon
from app.time import utcnow


def purchase(client):
    admin = admin_headers(client)
    buyer = h(member(client, admin)["access_token"])
    assert client.post(
        "/api/v1/admin/commerce/products",
        headers=admin,
        json=dict(
            sku="refund_pack",
            kind="token",
            title="合成额度",
            price_cents=500,
            token_units=500,
            token_valid_days=365,
        ),
    ).is_success
    code = discount_coupon(client, admin, buyer, "token_refund_discount")
    result = client.post(
        "/api/v1/commerce/manual-orders",
        headers=buyer,
        json=dict(sku="refund_pack", idempotency_key="token-refund-01", coupon_code=code),
    )
    assert result.is_success, result.text
    order = result.json()["data"]
    assert order["amount_cents"] == 400
    url = f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition"
    for step in ("confirm", "fulfill"):
        assert client.post(url, headers=admin, json={"action": step}).is_success
    return lambda: client.post(url, headers=admin, json={"action": "refund", "note": "合成对账"})


def snapshot(sessions):
    with sessions() as db:
        return [
            db.execute(select(model.__table__).order_by(model.id)).all()
            for model in (
                CommerceManualOrder,
                AIWalletBucket,
                AIWalletEvent,
                CommerceManualLedger,
                Audit,
            )
        ]


@pytest.mark.parametrize(
    "fault",
    [
        "exhausted",
        "reserved",
        "missing_units",
        "zero_units",
        "invalid_units",
        "float_units",
        "bool_units",
        "wrong_source",
        "wrong_currency",
        "wrong_price",
        "lost_confirmation",
        "no_cash",
        "duplicate_cash",
        "cash_amount",
        "cash_units",
        "no_token",
        "duplicate_token",
        "token_amount",
        "token_units",
        "cash_debit",
        "token_debit",
        "no_event",
        "duplicate_event",
        "event_amount",
        "other_buyer",
        "prior_refund",
        "refund_audit",
        *[
            "spent_zero_" + name
            for name in (
                "no_cash",
                "duplicate_cash",
                "cash_amount",
                "no_token",
                "duplicate_token",
                "token_units",
                "cash_debit",
            )
        ],
    ],
)
def test_unproven_token_refund_preserves_all_evidence(client, fault):
    refund = purchase(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        order = db.query(CommerceManualOrder).one()
        ledger = db.query(CommerceManualLedger).filter_by(order_id=order.id)
        cash = ledger.filter_by(account="cash").one()
        token = ledger.filter_by(account="token").one()
        bucket = db.query(AIWalletBucket).filter_by(grant_key=f"manual:{order.order_no}").one()
        grant = db.query(AIWalletEvent).filter_by(bucket_id=bucket.id).one()
        if fault.startswith("spent_zero_"):
            order.product_snapshot = {**order.product_snapshot, "token_units": 0}
            bucket.available = 0
            fault = fault.removeprefix("spent_zero_")
        if fault in {"exhausted", "missing_units", "zero_units", "invalid_units"}:
            bucket.available = 0
        if fault == "reserved":
            bucket.available, bucket.reserved = 499, 1
        elif fault == "missing_units":
            order.product_snapshot = {
                k: v for k, v in order.product_snapshot.items() if k != "token_units"
            }
        elif fault in {"zero_units", "invalid_units", "float_units", "bool_units"}:
            units = {
                "zero_units": 0,
                "invalid_units": "bad",
                "float_units": 500.5,
                "bool_units": True,
            }
            order.product_snapshot = {**order.product_snapshot, "token_units": units[fault]}
        elif fault == "wrong_source":
            order.source = "gift"
        elif fault == "wrong_currency":
            order.currency = "USD"
        elif fault == "wrong_price":
            order.discount_cents += 1
        elif fault == "lost_confirmation":
            order.confirmed_at = None
        elif fault in {"no_cash", "no_token", "no_event"}:
            db.delete({"no_cash": cash, "no_token": token, "no_event": grant}[fault])
        elif fault in {"duplicate_cash", "duplicate_token", "cash_debit", "token_debit"}:
            entry = cash if "cash" in fault else token
            db.add(
                CommerceManualLedger(
                    order_id=order.id,
                    account=entry.account,
                    direction="debit" if fault.endswith("_debit") else "credit",
                    amount_cents=entry.amount_cents,
                    units=entry.units,
                )
            )
        elif fault in {"cash_amount", "token_amount"}:
            entry = cash if fault == "cash_amount" else token
            entry.amount_cents += 1
        elif fault in {"cash_units", "token_units"}:
            entry = cash if fault == "cash_units" else token
            entry.units += 1
        elif fault == "event_amount":
            grant.available_delta -= 1
        elif fault in {"duplicate_event", "prior_refund"}:
            db.add(
                AIWalletEvent(
                    bucket_id=bucket.id,
                    actor_id=order.user_id,
                    kind="grant" if fault == "duplicate_event" else "refund",
                    available_delta=500 if fault == "duplicate_event" else -500,
                    reserved_delta=0,
                )
            )
        elif fault == "other_buyer":
            db.add(
                AIWalletBucket(user_id=order.reviewer_id, grant_key=bucket.grant_key, available=500)
            )
        elif fault == "refund_audit":
            db.add(
                Audit(
                    action="admin.commerce.manual.refund",
                    detail=order.order_no,
                    user_id=order.reviewer_id,
                )
            )
    before = snapshot(sessions)
    result = refund()
    assert result.status_code == 409, result.text
    assert "人工对账" in result.text and "勿再次转账" in result.text
    assert snapshot(sessions) == before


@pytest.mark.parametrize(
    "state,release,expected",
    [
        ("canceled", 50, 200),
        ("canceled", 49, 409),
        ("reserved", 50, 409),
        ("unknown", 50, 409),
    ],
)
def test_token_refund_checks_released_holds(client, state, release, expected):
    refund = purchase(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        order = db.query(CommerceManualOrder).one()
        bucket = db.query(AIWalletBucket).filter_by(grant_key=f"manual:{order.order_no}").one()
        db.add(
            AIPlatformConnection(
                id="synthetic",
                name="fixture",
                protocol="mock",
                base_url="https://fixture.invalid",
                key_cipher="unusable",
                enabled=False,
            )
        )
        db.flush()
        db.add(
            AIPlatformModel(
                id="synthetic-model",
                connection_id="synthetic",
                provider_model_id="fake",
                name="test",
            )
        )
        db.flush()
        db.add(
            AIWalletRun(
                id="synthetic-run",
                user_id=order.user_id,
                model_id="synthetic-model",
                request_key="fixture",
                request_hash="fixture",
                policy={},
                allocation=[{"bucket_id": bucket.id, "units": 50}],
                quoted_max=50,
                debited=0,
                state=state,
                expires_at=utcnow(),
                finished_at=utcnow() if state == "canceled" else None,
            )
        )
        db.flush()
        for kind, delta in (("reserve", -50), ("release", release)):
            db.add(
                AIWalletEvent(
                    bucket_id=bucket.id,
                    run_id="synthetic-run",
                    actor_id=order.user_id,
                    kind=kind,
                    available_delta=delta,
                    reserved_delta=-delta,
                )
            )
    before = snapshot(sessions)
    assert refund().status_code == expected
    if expected == 409:
        assert snapshot(sessions) == before


def test_unused_token_refund_audit_failure_and_concurrent_retry(client, monkeypatch):
    refund = purchase(client)
    sessions = client.app.state.session_factory
    before = snapshot(sessions)

    def fail(db, *args, **kwargs):
        db.flush()
        raise ApiError(503, 50301, "合成审计中断")

    with monkeypatch.context() as patch:
        patch.setattr(operations, "audit", fail)
        assert refund().status_code == 503
    assert snapshot(sessions) == before
    gate = Barrier(2)

    def run(_):
        gate.wait(timeout=15)
        return refund().status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(run, range(2))) == [200, 409]
    after = snapshot(sessions)
    assert refund().status_code == 409
    assert snapshot(sessions) == after
    with sessions() as db:
        order = db.query(CommerceManualOrder).one()
        assert order.status == "refunded"
        bucket = db.query(AIWalletBucket).filter_by(grant_key=f"manual:{order.order_no}").one()
        assert bucket.available == bucket.reserved == 0
        event = db.query(AIWalletEvent).filter_by(bucket_id=bucket.id, kind="refund").one()
        assert (event.available_delta, event.reserved_delta) == (-500, 0)
        debits = db.query(CommerceManualLedger).filter_by(order_id=order.id, direction="debit")
        assert sorted((row.account, row.amount_cents, row.units) for row in debits) == [
            ("cash", 400, 0),
            ("token", 400, 500),
        ]
        assert (
            db.query(Audit)
            .filter_by(action="admin.commerce.manual.refund", detail=order.order_no)
            .count()
            == 1
        )
