"""A restored balance alone cannot prove a refundable manual purchase."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.attributes import flag_modified

from app.errors import ApiError
from app.models import Audit, CommerceOrder
from app.models.ai import (
    AIPlatformConnection,
    AIPlatformModel,
    AIWalletBucket,
    AIWalletEvent,
    AIWalletRun,
)
from app.models.operations import CommerceManualLedger, CommerceManualOrder, GiftReceipt
from app.routers import operations
from app.services import commerce_manual_token_refund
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
                CommerceOrder,
                AIWalletBucket,
                AIWalletEvent,
                AIWalletRun,
                CommerceManualLedger,
                Audit,
            )
        ] + [db.execute(select(GiftReceipt.__table__).order_by(GiftReceipt.request_id)).all()]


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
        "membership_snapshot",
        "wrong_source",
        "wrong_currency",
        "wrong_price",
        "lost_confirmation",
        "cash_before_confirmation",
        "token_in_future",
        "grant_before_confirmation",
        "grant_in_future",
        "unfulfilled_refund",
        "unexpected_expiry",
        "missing_expiry",
        "mismatched_expiry",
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
        "cancel_audit",
        "reject_audit",
        "close_audit",
        "gift_audit",
        "gift_receipt",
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
        elif fault == "membership_snapshot":
            # A restored membership snapshot must not authorize either reversal,
            # even when all the original token postings are still present.
            order.product_snapshot = {**order.product_snapshot, "kind": "membership", "days": 30}
        elif fault == "wrong_source":
            order.source = "gift"
        elif fault == "wrong_currency":
            order.currency = "USD"
        elif fault == "wrong_price":
            order.discount_cents += 1
        elif fault == "lost_confirmation":
            order.confirmed_at = None
        elif fault == "cash_before_confirmation":
            cash.created_at = order.confirmed_at - timedelta(seconds=1)
        elif fault == "token_in_future":
            token.created_at = utcnow() + timedelta(days=1)
        elif fault == "grant_before_confirmation":
            grant.created_at = order.confirmed_at - timedelta(seconds=1)
        elif fault == "grant_in_future":
            grant.created_at = utcnow() + timedelta(days=1)
        elif fault == "unfulfilled_refund":
            db.add(Audit(action="admin.commerce.manual.unfulfilled_refund", detail=order.order_no))
        elif fault == "unexpected_expiry":
            assert order.product_snapshot["token_valid_days"] is None
            bucket.expires_at = order.fulfilled_at + timedelta(days=365)
        elif fault in {"missing_expiry", "mismatched_expiry"}:
            order.product_snapshot = {**order.product_snapshot, "token_valid_days": 30}
            if fault == "mismatched_expiry":
                bucket.expires_at = order.fulfilled_at + timedelta(days=31)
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
        elif fault == "gift_receipt":
            db.add(GiftReceipt(request_id="gift", fingerprint="fixture", order_no=order.order_no))
        elif fault == "cancel_audit":
            db.add(
                Audit(action="commerce.manual.cancel", detail=order.order_no, user_id=order.user_id)
            )
        elif fault in {"reject_audit", "close_audit", "gift_audit", "refund_audit"}:
            action = "admin.commerce.manual." + fault.removesuffix("_audit")
            db.add(Audit(action=action, detail=order.order_no, user_id=order.reviewer_id))
    before = snapshot(sessions)
    result = refund()
    assert result.status_code == 409, result.text
    assert "人工对账" in result.text and "勿再次转账" in result.text
    assert snapshot(sessions) == before


def synthetic_model(db):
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


def wallet_run(db, bucket, name, units, state="canceled"):
    run = AIWalletRun(
        id=name,
        user_id=bucket.user_id,
        model_id="synthetic-model",
        request_key=name,
        request_hash="fixture",
        policy={},
        allocation=[{"bucket_id": bucket.id, "units": units}],
        quoted_max=units,
        debited=0,
        state=state,
        expires_at=utcnow(),
        finished_at=utcnow() if state in {"canceled", "succeeded"} else None,
    )
    db.add(run)
    db.flush()
    return run


def wallet_event(db, bucket, run, delta):
    db.add(
        AIWalletEvent(
            bucket_id=bucket.id,
            run_id=run.id,
            actor_id=bucket.user_id,
            kind="reserve" if delta < 0 else "release",
            available_delta=delta,
            reserved_delta=-delta,
        )
    )
    db.flush()


def check_refund(sessions, refund, expected=409):
    before = snapshot(sessions)
    result = refund()
    assert result.status_code == expected, result.text
    if expected == 409:
        assert "人工对账" in result.text and "勿再次转账" in result.text
        assert snapshot(sessions) == before


@pytest.mark.parametrize(
    "restore,expected",
    [
        ("online_number", 409),
        ("online_number_with_history", 409),
        ("online_collision", 409),
        ("bare_prefix", 409),
        ("oversized", 409),
        ("stale_bucket", 409),
        ("unrelated_online_order", 200),
        ("intact", 200),
    ],
)
def test_token_refund_requires_distinct_manual_number(client, restore, expected):
    purchase(client)
    admin = admin_headers(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        order = db.query(CommerceManualOrder).one()
        original = order.order_no
        bucket = db.query(AIWalletBucket).filter_by(grant_key="manual:" + original).one()
        assert order.status == "fulfilled" and bucket.available == 500
        number = {
            "online_number": "YS7",
            "online_number_with_history": "YS7",
            "bare_prefix": "MO",
            "oversized": "MO" + "1" * 30,
            "stale_bucket": "MO7",
        }.get(restore, original)
        order.order_no = number
        if restore != "stale_bucket":
            bucket.grant_key = "manual:" + number
        if restore == "online_number_with_history":
            assert db.query(Audit).filter_by(detail=original).update({"detail": number}) > 0
        if restore in {"online_number_with_history", "online_collision", "unrelated_online_order"}:
            db.add(
                CommerceOrder(
                    order_no="YS7" if restore == "unrelated_online_order" else number,
                    user_id=order.user_id,
                    product_id=order.product_id,
                    product_snapshot=order.product_snapshot,
                    amount_cents=order.amount_cents,
                    discount_cents=order.discount_cents,
                )
            )

    def refund():
        return client.post(
            f"/api/v1/admin/commerce/manual-orders/{number}/transition",
            headers=admin,
            json={"action": "refund", "note": "合成对账"},
        )

    check_refund(sessions, refund, expected)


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
        synthetic_model(db)
        run = wallet_run(db, bucket, "hold", 50, state)
        wallet_event(db, bucket, run, -50)
        wallet_event(db, bucket, run, release)
    check_refund(sessions, refund, expected)


@pytest.mark.parametrize("history", ["duplicate", "different", "pair"])
def test_token_refund_rejects_replayed_history(client, monkeypatch, history):
    refund = purchase(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        bucket = db.query(AIWalletBucket).filter(AIWalletBucket.grant_key.like("manual:%")).one()
        synthetic_model(db)
        run = wallet_run(db, bucket, "hold", 50)
        wallet_event(db, bucket, run, -50)
        wallet_event(db, bucket, run, 50)
        # The migrated schema forbids a second event of the same kind.
        for delta in (-50, -40, 50):
            with pytest.raises(IntegrityError), db.begin_nested():
                wallet_event(db, bucket, run, delta)

    # Simulate a damaged restore at the read boundary without removing the constraint.
    original = commerce_manual_token_refund._event_rows

    def replayed(db, bucket):
        grant, reserve, release = original(db, bucket)
        if history == "pair":
            return iter([grant, reserve, release, reserve, release])
        extra = reserve
        if history == "different":
            extra = (*reserve[:3], -40, 40, reserve[5])
        return iter([grant, extra, reserve, release])

    with monkeypatch.context() as patch:
        patch.setattr(commerce_manual_token_refund, "_event_rows", replayed)
        check_refund(sessions, refund)
    check_refund(sessions, refund, 200)


@pytest.mark.parametrize(
    "second,overlap,expected",
    [(200, True, 200), (201, True, 409), (300, True, 409), (300, False, 200)],
)
def test_token_refund_checks_each_interleaved_balance(client, second, overlap, expected):
    refund = purchase(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        bucket = db.query(AIWalletBucket).filter(AIWalletBucket.grant_key.like("manual:%")).one()
        synthetic_model(db)
        a = wallet_run(db, bucket, "a", 300)
        b = wallet_run(db, bucket, "b", second)
        wallet_event(db, bucket, a, -300)
        if overlap:
            wallet_event(db, bucket, b, -second)
        wallet_event(db, bucket, a, 300)
        if not overlap:
            wallet_event(db, bucket, b, -second)
        wallet_event(db, bucket, b, second)
    check_refund(sessions, refund, expected)


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "duplicate",
        "units",
        "boolean",
        "malformed",
        "quote",
        "debited",
        "split",
        "split_debit",
    ],
)
def test_token_refund_matches_run_allocation(client, fault):
    refund = purchase(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        bucket = db.query(AIWalletBucket).filter(AIWalletBucket.grant_key.like("manual:%")).one()
        synthetic_model(db)
        run = wallet_run(db, bucket, "hold", 50, "succeeded")
        if fault == "missing":
            run.allocation = []
        elif fault == "duplicate":
            run.allocation = [{"bucket_id": bucket.id, "units": 25}] * 2
        elif fault == "units":
            run.allocation = [{"bucket_id": bucket.id, "units": 49}]
            run.quoted_max = 49
        elif fault == "boolean":
            run.allocation = [{"bucket_id": True, "units": 50}]
            # True == 1, so dirty tracking can miss the restored JSON type.
            flag_modified(run, "allocation")
            db.flush()
            db.refresh(run)
            assert run.allocation[0]["bucket_id"] is True
        elif fault == "malformed":
            run.allocation = [None]
        elif fault == "quote":
            run.quoted_max = 51
        elif fault == "debited":
            run.debited = 1
        elif fault in {"split", "split_debit"}:
            # Settlement consumes earlier allocations first.
            first = AIWalletBucket(user_id=bucket.user_id, grant_key="manual:fixture", available=0)
            db.add(first)
            db.flush()
            run.allocation = [{"bucket_id": first.id, "units": 20}, *run.allocation]
            run.quoted_max = 70
            run.debited = 20 if fault == "split" else 21
        wallet_event(db, bucket, run, -50)
        wallet_event(db, bucket, run, 50)
    check_refund(sessions, refund, 200 if fault == "split" else 409)


def test_unused_token_refund_audit_failure_and_concurrent_retry(client, monkeypatch):
    refund = purchase(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        other = db.query(CommerceManualOrder).one().order_no + "0"
        db.add(GiftReceipt(request_id="other", fingerprint="fixture", order_no=other))
        db.add(Audit(action="admin.commerce.manual.gift", detail=other))
        db.add(Audit(action="commerce.manual.cancel", detail=other))
        db.add(Audit(action="admin.commerce.manual.reject", detail=other))
        db.add(Audit(action="admin.commerce.manual.close", detail=other))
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


@pytest.mark.parametrize("same_bucket", [True, False])
def test_token_refund_checks_spent_allocation_even_without_events(client, same_bucket):
    refund = purchase(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        bucket = db.query(AIWalletBucket).filter(AIWalletBucket.grant_key.like("manual:%")).one()
        synthetic_model(db)
        if not same_bucket:
            bucket = AIWalletBucket(user_id=bucket.user_id, grant_key="manual:other", available=0)
            db.add(bucket)
            db.flush()
        run = wallet_run(db, bucket, "spent", 50, "succeeded")
        run.debited = 50
        # A restore lost the reserve and settle rows, leaving a full order bucket.
    check_refund(sessions, refund, 409 if same_bucket else 200)


@pytest.mark.parametrize("days", [None, 30])
def test_unused_legacy_token_grant_with_matching_expiry(client, days):
    refund = purchase(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        order = db.query(CommerceManualOrder).one()
        bucket = db.query(AIWalletBucket).filter_by(grant_key=f"manual:{order.order_no}").one()
        snapshot = dict(order.product_snapshot)
        if days is None:
            # Missing on old orders meant 365 days. Explicit null is perpetual.
            snapshot.pop("token_valid_days")
        else:
            snapshot["token_valid_days"] = days
        order.product_snapshot = snapshot
        bucket.expires_at = order.fulfilled_at + timedelta(days=days or 365)
    check_refund(sessions, refund, 200)


@pytest.mark.parametrize("reference", ["original", "split", "text_id", "own"])
def test_token_refund_checks_other_owners_allocations_without_events(
    client, reference, monkeypatch
):
    monkeypatch.setattr(commerce_manual_token_refund, "_RUN_PAGE_SIZE", 1)
    refund = purchase(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        order = db.query(CommerceManualOrder).one()
        original = db.query(AIWalletBucket).filter_by(grant_key=f"manual:{order.order_no}").one()
        assert original.available == 500 and order.reviewer_id != original.user_id
        synthetic_model(db)
        other = AIWalletBucket(user_id=order.reviewer_id, grant_key="manual:other", available=0)
        db.add(other)
        db.flush()
        wallet_run(db, other, "earlier", 10, "canceled")
        run = wallet_run(db, other, "other-spent", 50, "succeeded")
        run.debited = 50
        if reference == "original":
            run.allocation = [{"bucket_id": original.id, "units": 50}]
        elif reference == "text_id":
            run.allocation = [{"bucket_id": str(original.id), "units": 50}]
        elif reference == "split":
            run.allocation = [
                {"bucket_id": other.id, "units": 20},
                {"bucket_id": original.id, "units": 30},
            ]
        # Neither reserve nor settle survived the restore.
    check_refund(sessions, refund, 200 if reference == "own" else 409)


def test_token_refund_rejects_incomplete_run_check(client, monkeypatch):
    refund = purchase(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        order = db.query(CommerceManualOrder).one()
        synthetic_model(db)
        other = AIWalletBucket(user_id=order.reviewer_id, grant_key="manual:other", available=0)
        db.add(other)
        db.flush()
        wallet_run(db, other, "unrelated", 50)
    monkeypatch.setattr(commerce_manual_token_refund, "_RUN_PAGE_SIZE", 1)
    ticks = iter([0, commerce_manual_token_refund._RUN_CHECK_SECONDS + 1])
    monkeypatch.setattr(commerce_manual_token_refund, "monotonic", lambda: next(ticks))
    check_refund(sessions, refund)
