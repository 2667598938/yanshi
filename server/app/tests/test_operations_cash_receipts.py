"""Synthetic manual receipt and refund records. No payment adapter is involved."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import select

from app.errors import ApiError
from app.models import Audit, User
from app.models.ai import AIWalletBucket
from app.models.marketing import MarketingCoupon
from app.models.operations import CommerceManualLedger, CommerceManualOrder, ManualCashReceipt
from app.routers import operations
from app.services.commerce import finance_summary
from app.tests.test_confirmed_safety import ADMIN, BASE, coupon_status, prepare
from app.tests.test_help import admin_headers
from app.tests.test_operations import manual_action
from app.tests.test_order_coupons import discount_coupon


def refund_record(row):
    return {
        "amount_cents": row["amount_cents"],
        "currency": row["currency"],
        "payment_reference": manual_action(row)["evidence"]["reference"],
        "refund_completed": True,
        "refund_reference": "fixture-refund-449",
        "note": "合成全额退款已核实",
    }


def settlement_state(client):
    with client.app.state.session_factory() as db:
        tables = (
            CommerceManualOrder,
            ManualCashReceipt,
            CommerceManualLedger,
            MarketingCoupon,
            AIWalletBucket,
            Audit,
        )
        rows = [
            db.execute(select(m.__table__).order_by(*m.__table__.primary_key)).all() for m in tables
        ]
        return rows, db.execute(
            select(User.id, User.vip_permanent, User.vip_until).order_by(User.id)
        ).all()


def test_same_price_refund_requires_original_payment(client):
    transition, buyer, first_code, first, _ = prepare(client)
    admin = admin_headers(client)
    assert transition("confirm").is_success
    second_code = discount_coupon(client, admin, buyer, "manual_sameprice_b")
    second = client.post(
        BASE,
        headers=buyer,
        json={"sku": "vip_monthly", "coupon_code": second_code, "idempotency_key": "same-price-b"},
    ).json()["data"]
    path = f"{ADMIN}/{second['order_no']}"
    assert client.post(path + "/transition", headers=admin, json=manual_action(second)).is_success
    assert first["amount_cents"] == second["amount_cents"] > 0
    assert first["currency"] == second["currency"]

    def record(body):
        return client.post(path + "/record-unfulfilled-refund", headers=admin, json=body)

    before = settlement_state(client)
    legacy = refund_record(first)
    del legacy["payment_reference"]
    assert record(legacy).status_code == 400
    assert record(refund_record(first)).status_code == 409
    assert settlement_state(client) == before
    for code in (first_code, second_code):
        assert coupon_status(client, buyer, code)["status"] == "locked"
    body = refund_record(second) | {"refund_reference": "fixture-refund-b"}
    result = record(body)
    assert result.is_success
    assert (
        result.json()
        == record(body).json()
        == client.get(path + "/cash-receipt", headers=admin).json()
    )
    assert (
        record(body | {"payment_reference": refund_record(first)["payment_reference"]}).status_code
        == 409
    )
    assert coupon_status(client, buyer, first_code)["status"] == "locked"
    assert coupon_status(client, buyer, second_code)["status"] == "active"
    with client.app.state.session_factory() as db:
        assert (
            db.query(CommerceManualOrder).filter_by(order_no=first["order_no"]).one().status
            == "confirmed"
        )
        assert (
            db.query(ManualCashReceipt).filter_by(refund_reference=body["refund_reference"]).count()
            == 1
        )
        assert (
            db.query(Audit)
            .filter_by(action="admin.commerce.manual.unfulfilled_refund")
            .one()
            .detail
            == second["order_no"]
        )


@pytest.mark.parametrize(
    "damage",
    [
        "reference",
        "channel",
        "before_confirmation",
        "future_refund",
        "missing_refund_reference",
        "stale_confirmed",
        "ledger",
        "missing_audit",
        "duplicate_audit",
        "wrong_actor",
        "wrong_buyer",
        "stale_audit",
        "grant",
        "reviewer",
    ],
)
def test_restored_refund_requires_complete_evidence(client, damage):
    transition, _, _, row, uid = prepare(client)
    admin = admin_headers(client)
    assert transition("confirm").is_success
    path = f"{ADMIN}/{row['order_no']}"

    def record():
        return client.post(
            path + "/record-unfulfilled-refund", headers=admin, json=refund_record(row)
        )

    assert record().is_success
    with client.app.state.session_factory.begin() as db:
        order = db.query(CommerceManualOrder).one()
        cash = db.query(ManualCashReceipt).one()
        audit = db.query(Audit).filter_by(action="admin.commerce.manual.unfulfilled_refund").one()
        if damage == "reference":
            cash.payment_reference = ""
        elif damage == "channel":
            cash.payment_channel = "other"
        elif damage == "before_confirmation":
            cash.confirmed_at = order.confirmed_at - timedelta(days=1)
        elif damage == "future_refund":
            order.cancelled_at = cash.refunded_at = cash.refunded_at + timedelta(days=1)
        elif damage == "missing_refund_reference":
            cash.refund_reference = None
        elif damage == "stale_confirmed":
            order.status = "confirmed"
            order.cancelled_at = None
            cash.refund_reference = cash.refund_note = cash.refunded_by = cash.refunded_at = None
        elif damage == "ledger":
            db.add(
                CommerceManualLedger(order_id=order.id, account="membership", direction="credit")
            )
        elif damage == "missing_audit":
            db.delete(audit)
        elif damage == "duplicate_audit":
            db.add(
                Audit(
                    action=audit.action, actor_id=audit.actor_id, user_id=uid, detail=order.order_no
                )
            )
        elif damage == "wrong_actor":
            audit.actor_id = uid
        elif damage == "wrong_buyer":
            audit.user_id = audit.actor_id
        elif damage == "stale_audit":
            audit.created_at = cash.refunded_at - timedelta(days=1)
        elif damage == "grant":
            db.add(AIWalletBucket(user_id=uid, grant_key="manual:" + order.order_no, available=1))
        elif damage == "reviewer":
            order.reviewer_id = uid
    before = settlement_state(client)
    read, replay = client.get(path + "/cash-receipt", headers=admin), record()
    assert (read.status_code, replay.status_code) == (409, 409)
    for result in (read, replay):
        assert "人工对账" in result.text and "勿再次转账" in result.text
    assert settlement_state(client) == before


def test_pending_cash_and_permanent_refund(client, monkeypatch):
    transition, buyer, code, row, uid = prepare(client)
    admin = admin_headers(client)
    session = client.app.state.session_factory
    path = f"{ADMIN}/{row['order_no']}"
    receipt = path + "/cash-receipt"
    refund = path + "/record-unfulfilled-refund"
    payload = refund_record(row)

    def record(**change):
        return client.post(refund, headers=admin, json=payload | change)

    assert record().status_code == 409
    assert transition("confirm").status_code == 200
    assert transition("confirm").status_code == 409
    assert client.get(receipt, headers=buyer).status_code == 403
    assert client.post(refund, headers=buyer, json=payload).status_code == 403
    info = client.get(receipt, headers=admin).json()["data"]
    assert info["amount_cents"] == row["amount_cents"] > 0
    with session.begin() as db:
        assert db.query(ManualCashReceipt).one().user_id == uid
        db.get(User, uid).vip_permanent = True
    assert transition("fulfill").status_code == 409
    assert record(amount_cents=row["amount_cents"] + 1).status_code == 409
    assert record(currency="USD").status_code == 409
    assert record(refund_completed=False).status_code == 400
    assert record(note="   ").status_code == 400
    assert transition("refund").status_code == 409

    def interrupted(db, *args, **kwargs):
        db.flush()
        raise ApiError(503, 50301, "测试审计中断")

    with monkeypatch.context() as patch:
        patch.setattr(operations, "audit", interrupted)
        assert record().status_code == 503
    assert coupon_status(client, buyer, code)["status"] == "locked"
    with session() as db:
        assert db.query(CommerceManualOrder).one().status == "confirmed"
        assert db.query(ManualCashReceipt).one().refund_reference is None
    start = Barrier(2)

    def concurrent():
        start.wait(timeout=10)
        return record()

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(concurrent) for _ in range(2)]
        responses = [future.result(timeout=30) for future in futures]
    assert all(response.status_code == 200 for response in responses)
    assert responses[0].json() == responses[1].json() == client.get(receipt, headers=admin).json()
    assert record(refund_reference="changed").status_code == 409
    assert transition("fulfill").status_code == 409
    assert coupon_status(client, buyer, code)["status"] == "active"
    with session() as db:
        assert db.get(User, uid).vip_permanent and db.get(User, uid).vip_until is None
        assert db.query(CommerceManualLedger).count() == 0
        assert db.query(CommerceManualOrder).one().status == "refunded"
        cash = db.query(ManualCashReceipt).one()
        assert cash.refund_reference == payload["refund_reference"] and cash.refunded_at
        audit = db.query(Audit).filter_by(action="admin.commerce.manual.unfulfilled_refund").one()
        assert audit.actor_id == cash.refunded_by and audit.user_id == uid
        totals = finance_summary(db)
        assert totals["manual_paid_cents"] == totals["manual_refunded_cents"] == 0


def test_confirmation_rollback_and_missing_historical_receipt(client, monkeypatch):
    transition, buyer, code, row, _ = prepare(client)
    session = client.app.state.session_factory

    def interrupted(db, *args, **kwargs):
        db.flush()
        raise ApiError(503, 50301, "测试审计中断")

    with monkeypatch.context() as patch:
        patch.setattr(operations, "audit", interrupted)
        assert transition("confirm").status_code == 503
    with session() as db:
        assert db.query(ManualCashReceipt).count() == 0
        assert db.query(CommerceManualOrder).one().confirmed_at is None
    assert transition("confirm").status_code == 200
    with session.begin() as db:
        db.delete(db.query(ManualCashReceipt).one())
    assert transition("fulfill").status_code == 409
    assert (
        client.post(
            f"{ADMIN}/{row['order_no']}/record-unfulfilled-refund",
            headers=admin_headers(client),
            json=refund_record(row),
        ).status_code
        == 409
    )
    assert coupon_status(client, buyer, code)["status"] == "locked"
    with session() as db:
        assert db.query(CommerceManualOrder).one().status == "confirmed"
        assert db.query(CommerceManualLedger).count() == 0


def test_receipt_prevents_stale_unpaid_state_from_cancelling(client):
    transition, buyer, code, row, _ = prepare(client)
    assert transition("confirm").is_success
    with client.app.state.session_factory.begin() as db:
        order = db.query(CommerceManualOrder).one()
        order.amount_cents = 0
    assert transition("fulfill").status_code == 409
    with client.app.state.session_factory.begin() as db:
        order = db.query(CommerceManualOrder).one()
        order.amount_cents = row["amount_cents"]
        order.status = "awaiting_review"
        order.confirmed_at = None
    for action in ("close", "reject", "confirm"):
        assert transition(action).status_code == 409
    assert client.post(f"{BASE}/{row['order_no']}/cancel", headers=buyer).status_code == 409
    assert coupon_status(client, buyer, code)["status"] == "locked"


def test_refund_reference_is_unique_and_fulfillment_cannot_be_reversed_twice(client):
    transition, buyer, _, first, _ = prepare(client)
    admin = admin_headers(client)
    assert transition("confirm").is_success

    def record(row, reference):
        body = refund_record(row)
        body["refund_reference"] = reference
        return client.post(
            f"{ADMIN}/{row['order_no']}/record-unfulfilled-refund", headers=admin, json=body
        )

    assert record(first, "same-evidence").is_success
    second = client.post(
        BASE, headers=buyer, json={"sku": "vip_monthly", "idempotency_key": "other-confirmed"}
    ).json()["data"]
    path = f"{ADMIN}/{second['order_no']}/transition"
    assert client.post(path, headers=admin, json=manual_action(second)).is_success
    assert record(second, "same-evidence").status_code == 409
    assert client.post(path, headers=admin, json={"action": "fulfill"}).is_success
    assert record(second, "new-evidence").status_code == 409
    with client.app.state.session_factory() as db:
        cash = db.query(CommerceManualLedger).filter_by(account="cash").one()
        assert cash.direction == "credit" and cash.amount_cents == second["amount_cents"]
        assert db.get(ManualCashReceipt, cash.order_id).refund_reference is None


@pytest.mark.parametrize("action", ["fulfill", "record", "reconcile", "read", "zero"])
def test_fulfillment_audit_survives_partial_restore(client, action):
    _, buyer, _, _, _ = prepare(client)
    admin = admin_headers(client)
    row = client.post(
        BASE, headers=buyer, json={"sku": "vip_monthly", "idempotency_key": "restored-fulfillment"}
    ).json()["data"]
    number = row["order_no"]
    path = f"{ADMIN}/{number}"
    for step in ("confirm", "fulfill"):
        response = client.post(path + "/transition", headers=admin, json=manual_action(row, step))
        assert response.is_success

    # Restore the order and postings from before fulfillment, leaving the
    # issued membership and committed audit intact. Never grant it again.
    with client.app.state.session_factory.begin() as db:
        order = db.query(CommerceManualOrder).filter_by(order_no=number).one()
        assert (
            db.query(Audit).filter_by(action="admin.commerce.manual.fulfill", detail=number).count()
            == 1
        )
        order.status = "confirmed"
        order.fulfilled_at = None
        removed = db.query(CommerceManualLedger).filter_by(order_id=order.id).delete()
        assert removed == 2
        if action in {"reconcile", "zero"}:
            db.delete(db.get(ManualCashReceipt, order.id))
        if action == "zero":
            order.amount_cents = 0

    before = settlement_state(client)
    if action == "record":
        response = client.post(
            path + "/record-unfulfilled-refund", headers=admin, json=refund_record(row)
        )
    elif action == "reconcile":
        response = client.post(
            path + "/reconcile-receipt", headers=admin, json=manual_action(row)["evidence"]
        )
    elif action == "read":
        response = client.get(path + "/cash-receipt", headers=admin)
    else:
        response = client.post(path + "/transition", headers=admin, json={"action": "fulfill"})
    assert response.status_code == 409
    assert "人工对账" in response.text and "勿再次转账" in response.text
    assert settlement_state(client) == before


@pytest.mark.parametrize("action", ["cancel", "close", "reject", "confirm", "reconcile"])
def test_missing_receipt_cannot_erase_collection_history(client, action):
    transition, buyer, code, row, _ = prepare(client)
    admin = admin_headers(client)
    assert transition("confirm").is_success
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        db.delete(db.query(ManualCashReceipt).one())
        if action != "reconcile":
            order = db.query(CommerceManualOrder).one()
            order.status = "awaiting_review"
            order.confirmed_at = None

    number = row["order_no"]
    if action == "reconcile":
        url = f"{ADMIN}/{number}/reconcile-receipt"
        evidence = manual_action(row)["evidence"]
        assert client.post(url, headers=admin, json=evidence).is_success
        with sessions.begin() as db:
            db.delete(db.query(ManualCashReceipt).one())
    before = settlement_state(client)
    if action == "cancel":
        result = client.post(f"{BASE}/{number}/cancel", headers=buyer)
    elif action == "reconcile":
        result = client.post(url, headers=admin, json=evidence | {"reference": "replacement"})
    else:
        result = transition(action)
    assert result.status_code == 409
    assert "人工对账" in result.text and "勿再次转账" in result.text
    assert settlement_state(client) == before
    assert coupon_status(client, buyer, code)["status"] == "locked"


def test_receipt_downgrade_keeps_evidence(tmp_path, monkeypatch):
    from pathlib import Path

    from alembic.config import Config
    from sqlalchemy import create_engine

    from alembic import command

    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "manual.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "f203b4c1569e")
    command.downgrade(config, "-1")
    command.upgrade(config, "f203b4c1569e")
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO commerce_manual_cash_receipts (order_id,user_id,confirmed_by,confirmed_at,amount_cents,currency,payment_channel,payment_reference) VALUES (1,2,1,'2026-01-01 00:00:00',100,'CNY','cash','fixture')"
        )
    with pytest.raises(RuntimeError, match="拒绝降级"):
        command.downgrade(config, "-1")
    with engine.connect() as conn:
        assert (
            conn.exec_driver_sql(
                "SELECT amount_cents FROM commerce_manual_cash_receipts"
            ).scalar_one()
            == 100
        )
        assert (
            conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            == "f203b4c1569e"
        )
    engine.dispose()


def test_confirm_requires_independent_evidence_and_reconciles_legacy(client):
    transition, buyer, _, first, _ = prepare(client)
    admin = admin_headers(client)
    path = f"{ADMIN}/{first['order_no']}"
    payload = manual_action(first)
    evidence = payload["evidence"]

    def send(data):
        return client.post(path + "/transition", headers=admin, json=data)

    assert send({"action": "confirm"}).status_code == 400
    for change, status in [
        ({"received": False}, 400),
        ({"amount_cents": first["amount_cents"] + 1}, 409),
        ({"currency": "USD"}, 409),
    ]:
        assert send(payload | {"evidence": evidence | change}).status_code == status
    assert send(payload).is_success
    with client.app.state.session_factory.begin() as db:
        db.delete(db.query(ManualCashReceipt).one())
    url = path + "/reconcile-receipt"
    assert client.post(url, headers=buyer, json=evidence).status_code == 403
    assert client.post(url, headers=admin, json=evidence | {"currency": "USD"}).status_code == 409
    info = client.post(url, headers=admin, json=evidence).json()["data"]
    assert info["payment_reference"] == evidence["reference"]
    assert info["payment_channel"] == evidence["channel"]
    assert client.post(url, headers=admin, json=evidence).status_code == 409
    second = client.post(
        BASE, headers=buyer, json={"sku": "vip_monthly", "idempotency_key": "repeat-evidence"}
    ).json()["data"]
    duplicate = manual_action(second)
    duplicate["evidence"]["reference"] = evidence["reference"]
    assert (
        client.post(
            f"{ADMIN}/{second['order_no']}/transition", headers=admin, json=duplicate
        ).status_code
        == 409
    )
    with client.app.state.session_factory() as db:
        assert db.query(ManualCashReceipt).count() == 1
        assert db.query(Audit).filter_by(action="admin.commerce.manual.reconcile").count() == 1
        assert (
            db.query(CommerceManualOrder).filter_by(order_no=second["order_no"]).one().confirmed_at
            is None
        )
    assert transition("fulfill").is_success


@pytest.mark.parametrize("action", ["fulfill", "record_refund"])
@pytest.mark.parametrize("invalid", ["reference", "channel", "future_receipt", "cancelled"])
def test_invalid_stored_receipt_blocks_settlement(client, action, invalid):
    transition, buyer, code, row, uid = prepare(client)
    admin = admin_headers(client)
    assert transition("confirm").is_success
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        cash = db.query(ManualCashReceipt).one()
        if invalid == "reference":
            cash.payment_reference = " "
        elif invalid == "channel":
            cash.payment_channel = "unknown"
        elif invalid == "cancelled":
            db.query(CommerceManualOrder).one().cancelled_at = cash.confirmed_at
        else:
            cash.confirmed_at += timedelta(days=1)
        cancelled_at = cash.confirmed_at if invalid == "cancelled" else None
        before = db.query(Audit).filter_by(detail=row["order_no"]).count()

    if action == "fulfill":
        result = transition("fulfill")
    else:
        result = client.post(
            f"{ADMIN}/{row['order_no']}/record-unfulfilled-refund",
            headers=admin,
            json=refund_record(row),
        )
    assert result.status_code == 409, result.text
    assert coupon_status(client, buyer, code)["status"] == "locked"
    with sessions() as db:
        order = db.query(CommerceManualOrder).one()
        assert order.status == "confirmed" and order.fulfilled_at is None
        assert order.cancelled_at == cancelled_at and db.get(User, uid).vip_until is None
        assert db.query(ManualCashReceipt).one().refund_reference is None
        assert db.query(CommerceManualLedger).count() == 0
        assert db.query(Audit).filter_by(detail=row["order_no"]).count() == before
