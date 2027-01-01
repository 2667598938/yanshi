"""Synthetic refunds whose cash already settled before membership ownership changed."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import event, select

from app.errors import ApiError
from app.models import Audit, CommerceLedger, CommerceOrder, CommercePayment, CommerceRefund, User
from app.routers import commerce as router
from app.services import commerce_membership_reviews
from app.tests.test_commerce import h, login, member
from app.tests.test_commerce_reservations import approve, buy, request
from app.time import utcnow

QUEUE = "/api/v1/admin/commerce/membership-reviews"


def prepare(client, *, partial=False):
    admin, buyer, number = buy(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        order = db.scalar(select(CommerceOrder).where(CommerceOrder.order_no == number))
        order.status = "partially_refunded" if partial else "refunded"
        order.refunded_cents = order.amount_cents // 2 if partial else order.amount_cents
        refund = CommerceRefund(
            refund_no="RF-early",
            user_id=order.user_id,
            order_id=order.id,
            amount_cents=order.refunded_cents,
            status="success",
            completed_at=utcnow(),
            membership_review_required=True,
            reason="原授权待核",
            provider_refund_no="fake-remote",
        )
        db.add(refund)
        db.flush()
        db.add(
            CommerceLedger(
                order_id=order.id,
                refund_id=refund.id,
                amount_cents=refund.amount_cents,
                account="cash",
                direction="debit",
            )
        )
        db.add(
            Audit(
                user_id=order.user_id,
                action="commerce.refund.membership_review",
                detail=refund.refund_no,
            )
        )
        payload = dict(
            order_no=number,
            amount_cents=refund.amount_cents,
            decision="keep_membership",
            note="已核对替代授权",
        )
    return admin, buyer, payload


def test_old_membership_review_search_cursor_and_receipt(client):
    admin, buyer, body = prepare(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        original = db.query(CommerceOrder).one()
        for i in range(101):
            db.add(
                CommerceRefund(
                    refund_no=f"RF-later-{i}",
                    user_id=original.user_id,
                    order_id=original.id,
                    amount_cents=1,
                    status="success",
                    completed_at=utcnow(),
                    reason="合成后续记录",
                    membership_review_required=True,
                )
            )
        before = db.get(User, original.user_id).vip_until

    def page(**params):
        response = client.get(QUEUE, headers=admin, params=params)
        assert response.status_code == 200, response.text
        return response.json()["data"]

    result = page(limit=1)
    assert result["total"] == 102 and result["items"][0]["refund_no"] == "RF-early"
    assert page(order_no="missing")["total"] == 0
    assert page(order_no=body["order_no"])["total"] == 102
    assert page(refund_no="RF-early")["total"] == 1
    assert client.get(QUEUE, headers=buyer).status_code == 403
    url = QUEUE + "/RF-early"
    assert client.post(url, headers=buyer, json=body).status_code == 403
    assert client.post(url, headers=admin, json=body | {"amount_cents": 2}).status_code == 409
    assert client.post(url, headers=admin, json=body | {"order_no": "other"}).status_code == 409
    assert client.post(url, headers=admin, json=body | {"note": " "}).status_code in (400, 422)
    original = client.post(url, headers=admin, json=body)
    assert original.status_code == 200, original.text
    receipt = original.json()["data"]
    assert (
        receipt["status"] == "resolved" and receipt["actor_id"] and receipt["note"] == body["note"]
    )
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    assert client.get(url, headers=admin).json()["data"] == receipt
    assert client.get(url, headers=buyer).status_code == 403
    assert client.post(url, headers=admin, json=body).json()["data"] == receipt
    assert client.post(url, headers=admin, json=body | {"note": "不同处置"}).status_code == 409
    assert page(refund_no="RF-early")["total"] == 0
    next_page = page(limit=100, after=result["next_after"], through=result["through"])
    assert next_page["total"] == 101 and len(next_page["items"]) == 100
    assert (
        page(after=next_page["next_after"], through=result["through"])["items"][0]["refund_no"]
        == "RF-later-100"
    )
    with sessions() as db:
        order = db.query(CommerceOrder).one()
        assert db.get(User, order.user_id).vip_until == before
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 1
        assert (
            not db.query(CommerceRefund)
            .filter_by(refund_no="RF-early")
            .one()
            .membership_review_required
        )
    # A restored order can lose evidence even after being removed from the
    # queue. It must be reachable again ahead of 101 newer entries.
    with sessions.begin() as db:
        db.delete(db.query(CommerceLedger).filter_by(direction="debit").one())
    recovered = page(limit=1)
    assert recovered["total"] == 102 and recovered["items"][0]["refund_no"] == "RF-early"
    following = page(limit=1, after=recovered["next_after"], through=recovered["through"])
    assert following["total"] == 102 and following["items"][0]["refund_no"] == "RF-later-0"


def test_queue_checks_restored_history_without_loading_entities(client):
    admin, _, body = prepare(client)
    assert client.post(QUEUE + "/RF-early", headers=admin, json=body).is_success
    sessions = client.app.state.session_factory

    def page():
        loaded = []
        with sessions() as db:
            event.listen(db, "loaded_as_persistent", lambda _, obj: loaded.append(type(obj)))
            result = commerce_membership_reviews.pending(db, "", "", 0, 0, 1)
            assert not loaded
            return result

    assert page()["total"] == 0
    with sessions.begin() as db:
        db.query(CommerceLedger).filter_by(direction="debit").one().amount_cents += 1
    result = page()
    assert result["total"] == 1
    assert result["items"][0]["refund_no"] == "RF-early"
    assert client.get(QUEUE + "/RF-early", headers=admin).status_code == 409


def test_review_locks_refund_and_rolls_back_with_audit(client, monkeypatch):
    admin, _, body = prepare(client)
    url = QUEUE + "/RF-early"
    sessions = client.app.state.session_factory
    member(client, admin, "reviewer@test.com")
    with sessions.begin() as db:
        db.query(User).filter_by(email="reviewer@test.com").one().role = "admin"
    other = h(login(client, "reviewer@test.com", "Friend2028")["access_token"])

    def fail(db, *args, **kwargs):
        db.flush()
        raise ApiError(503, 50301, "合成审计中断")

    with monkeypatch.context() as patch:
        patch.setattr(router, "audit", fail)
        assert client.post(url, headers=admin, json=body).status_code == 503
    assert client.get(QUEUE, headers=admin).json()["data"]["total"] == 1
    barrier = Barrier(2)

    def settle(headers):
        barrier.wait(timeout=15)
        return client.post(url, headers=headers, json=body).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(settle, [admin, other])) == [200, 409]
    assert client.get(QUEUE, headers=admin).json()["data"]["total"] == 0
    with sessions() as db:
        assert (
            db.query(Audit).filter(Audit.action.like("commerce.refund.reconciled.%")).count() == 1
        )
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 1


def test_no_receipt_for_ambiguous_cash(client):
    admin, _, body = prepare(client)
    with client.app.state.session_factory.begin() as db:
        debit = db.query(CommerceLedger).filter_by(direction="debit").one()
        db.add(
            CommerceLedger(
                order_id=debit.order_id,
                refund_id=debit.refund_id,
                account="cash",
                direction="debit",
                amount_cents=debit.amount_cents,
            )
        )
    assert client.post(QUEUE + "/RF-early", headers=admin, json=body).status_code == 409
    assert client.get(QUEUE, headers=admin).json()["data"]["total"] == 1


@pytest.mark.parametrize(
    "fault",
    [
        "duplicate",
        "wrong_owner",
        "missing_actor",
        "pending",
        "early",
        "future",
        "bad_json",
        "wrong_refund",
        "wrong_order",
        "wrong_amount",
    ],
)
def test_receipt_and_replay_reject_inconsistent_resolution(client, fault):
    admin, _, body = prepare(client)
    sessions = client.app.state.session_factory
    url = QUEUE + "/RF-early"
    assert client.post(url, headers=admin, json=body).is_success
    action = "commerce.refund.reconciled.RF-early"
    with sessions.begin() as db:
        refund = db.query(CommerceRefund).one()
        row = db.query(Audit).filter_by(action=action).one()
        if fault == "duplicate":
            db.add(
                Audit(actor_id=row.actor_id, user_id=row.user_id, action=action, detail=row.detail)
            )
        elif fault == "wrong_owner":
            assert row.actor_id != row.user_id
            row.user_id = row.actor_id
        elif fault == "missing_actor":
            row.actor_id = None
        elif fault == "pending":
            refund.membership_review_required = True
        elif fault == "early":
            row.created_at = refund.completed_at - timedelta(seconds=1)
        elif fault == "future":
            row.created_at = utcnow() + timedelta(days=1)
        elif fault == "bad_json":
            row.detail = "{"
        else:
            edits = {
                "wrong_refund": {"refund_no": "RF-other"},
                "wrong_order": {"order_no": "YS-other"},
                "wrong_amount": {"amount_cents": refund.amount_cents + 1},
            }
            row.detail = json.dumps(json.loads(row.detail) | edits[fault])
        before = db.get(User, refund.user_id).vip_until

    for response in (client.get(url, headers=admin), client.post(url, headers=admin, json=body)):
        assert response.status_code == 409, response.text
        assert "人工对账" in response.text and "勿再次转账" in response.text
    with sessions() as db:
        refund = db.query(CommerceRefund).one()
        assert refund.status == "success"
        assert refund.membership_review_required is (fault == "pending")
        assert db.get(User, refund.user_id).vip_until == before
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 1
        assert db.query(Audit).filter_by(action=action).count() == (
            2 if fault == "duplicate" else 1
        )


@pytest.mark.parametrize(
    "fault",
    [
        "missing_audit",
        "duplicate_audit",
        "wrong_owner",
        "future_refund",
        "missing_reference",
        "cash_units",
        "unrecorded_amount",
        "unverified_payment",
    ],
)
def test_unproven_refund_stays_pending(client, fault):
    admin, _, body = prepare(client)
    sessions = client.app.state.session_factory
    with sessions.begin() as db:
        order = db.query(CommerceOrder).one()
        refund = db.query(CommerceRefund).one()
        cash = db.query(CommerceLedger).filter_by(refund_id=refund.id).one()
        audit = db.query(Audit).filter_by(action="commerce.refund.membership_review").one()
        if fault == "missing_audit":
            db.delete(audit)
        elif fault == "duplicate_audit":
            db.add(Audit(user_id=order.user_id, action=audit.action, detail=refund.refund_no))
        elif fault == "wrong_owner":
            audit.user_id = db.query(User).filter(User.id != order.user_id).first().id
        elif fault == "future_refund":
            refund.completed_at = utcnow() + timedelta(days=1)
        elif fault == "missing_reference":
            refund.provider_refund_no = " "
        elif fault == "cash_units":
            cash.units = 1
        elif fault == "unverified_payment":
            db.query(CommercePayment).one().verified_at = None
        else:
            order.refunded_cents = 0
        original = (
            order.refunded_cents,
            cash.amount_cents,
            cash.units,
            db.get(User, order.user_id).vip_until,
        )

    url = QUEUE + "/RF-early"
    response = client.post(url, headers=admin, json=body)
    assert response.status_code == 409, response.text
    assert "人工对账" in response.text and "勿再次转账" in response.text
    assert client.get(url, headers=admin).status_code == 404
    assert client.get(QUEUE, headers=admin).json()["data"]["total"] == 1
    with sessions() as db:
        order = db.query(CommerceOrder).one()
        refund = db.query(CommerceRefund).one()
        cash = db.query(CommerceLedger).filter_by(refund_id=refund.id).one()
        assert refund.status == "success" and refund.membership_review_required
        assert (
            order.refunded_cents,
            cash.amount_cents,
            cash.units,
            db.get(User, order.user_id).vip_until,
        ) == original


@pytest.mark.parametrize(
    "fault",
    [
        "missing_review",
        "duplicate_review",
        "wrong_reviewer_target",
        "missing_cash",
        "duplicate_cash",
        "wrong_amount",
        "wrong_direction",
        "wrong_units",
        "missing_provider_reference",
        "lost_refund_total",
        "inflated_partial_total",
        "missing_payment",
        "duplicate_payment",
        "payment_amount",
        "payment_currency",
        "payment_reference",
        "payment_clock",
        "payment_state",
        "payment_after_refund",
    ],
)
def test_resolution_rechecks_settlement_after_restore(client, fault):
    admin, _, body = prepare(client, partial=fault == "inflated_partial_total")
    sessions = client.app.state.session_factory
    url = QUEUE + "/RF-early"
    first = client.post(url, headers=admin, json=body)
    assert first.status_code == 200 and first.json()["data"]["status"] == "resolved"
    with sessions.begin() as db:
        order = db.query(CommerceOrder).one()
        refund = db.query(CommerceRefund).one()
        cash = db.query(CommerceLedger).filter_by(refund_id=refund.id).one()
        review = db.query(Audit).filter_by(action="commerce.refund.membership_review").one()
        user = db.get(User, order.user_id)
        user.vip_until = utcnow() + timedelta(days=90)
        user.vip_source_order_no = "YS-new"
        payment = db.query(CommercePayment).one()
        if fault == "missing_review":
            db.delete(review)
        elif fault == "duplicate_review":
            db.add(Audit(user_id=order.user_id, action=review.action, detail=refund.refund_no))
        elif fault == "wrong_reviewer_target":
            review.user_id = first.json()["data"]["actor_id"]
        elif fault == "missing_cash":
            db.delete(cash)
        elif fault == "duplicate_cash":
            db.add(
                CommerceLedger(
                    order_id=order.id,
                    refund_id=refund.id,
                    account="cash",
                    direction="debit",
                    amount_cents=refund.amount_cents,
                )
            )
        elif fault == "wrong_amount":
            cash.amount_cents -= 1
        elif fault == "wrong_direction":
            cash.direction = "credit"
        elif fault == "wrong_units":
            cash.units = 1
        elif fault == "missing_provider_reference":
            refund.provider_refund_no = " "
        elif fault == "lost_refund_total":
            order.refunded_cents = 0
        elif fault == "missing_payment":
            db.delete(payment)
        elif fault == "duplicate_payment":
            db.add(
                CommercePayment(
                    order_id=order.id,
                    provider=payment.provider,
                    provider_trade_no="synthetic-second",
                    amount_cents=payment.amount_cents + 1,
                    status="refunded",
                    verified_at=payment.verified_at,
                )
            )
        elif fault == "payment_amount":
            payment.amount_cents += 1
        elif fault == "payment_currency":
            payment.currency = "USD"
        elif fault == "payment_reference":
            payment.provider_trade_no = " \t"
        elif fault == "payment_clock":
            order.paid_at = payment.verified_at - timedelta(seconds=1)
        elif fault == "payment_state":
            order.payment_status = "pending"
        elif fault == "payment_after_refund":
            refund.completed_at = payment.verified_at - timedelta(seconds=1)
        else:
            order.refunded_cents += 1

    def snapshot():
        with sessions() as db:
            order = db.query(CommerceOrder).one()
            user = db.get(User, order.user_id)
            return (
                user.vip_until,
                user.vip_source_order_no,
                *(
                    db.execute(select(model.__table__).order_by(model.id)).all()
                    for model in (
                        CommerceOrder,
                        CommercePayment,
                        CommerceRefund,
                        CommerceLedger,
                        Audit,
                    )
                ),
            )

    before = snapshot()
    read = client.get(url, headers=admin)
    retry = client.post(url, headers=admin, json=body)
    assert (read.status_code, retry.status_code) == (409, 409)
    for response in (read, retry):
        assert response.json()["detail"] == "membership_review_required"
        assert (
            "待核" in response.text
            and "人工对账" in response.text
            and "勿再次转账" in response.text
        )
    for params in ({"limit": 1}, {"refund_no": "RF-early"}, {"order_no": body["order_no"]}):
        result = client.get(QUEUE, headers=admin, params=params).json()["data"]
        assert result["total"] == 1 and result["next_after"] is None
        assert [(row["refund_no"], row["status"]) for row in result["items"]] == [
            ("RF-early", "pending")
        ]
    assert snapshot() == before


def test_receipt_accepts_a_later_distinct_cash_debit(client):
    admin, _, body = prepare(client, partial=True)
    url = QUEUE + "/RF-early"
    first = client.post(url, headers=admin, json=body)
    assert first.status_code == 200
    with client.app.state.session_factory.begin() as db:
        order = db.query(CommerceOrder).one()
        amount = order.amount_cents - order.refunded_cents
        order.refunded_cents += amount
        order.status = "refunded"
        payment = db.query(CommercePayment).one()
        payment.status = "refunded"
        db.add(
            CommercePayment(
                order_id=order.id,
                provider=payment.provider,
                provider_trade_no="synthetic-failed",
                amount_cents=payment.amount_cents,
                status="failed",
            )
        )
        other = CommerceRefund(
            refund_no="RF-second",
            order_id=order.id,
            user_id=order.user_id,
            amount_cents=amount,
            status="success",
            reason="已确认另一笔线下结算",
            completed_at=utcnow(),
            provider_refund_no="test-provider-second",
        )
        db.add(other)
        db.flush()
        db.add(
            CommerceLedger(
                order_id=order.id,
                refund_id=other.id,
                amount_cents=amount,
                account="cash",
                direction="debit",
            )
        )
    assert client.get(url, headers=admin).json()["data"] == first.json()["data"]
    assert client.post(url, headers=admin, json=body).json()["data"] == first.json()["data"]
    assert client.get(QUEUE, headers=admin).json()["data"]["total"] == 0


def test_lost_review_does_not_authorize_a_second_reversal(client):
    admin, buyer, body = prepare(client, partial=True)
    sessions = client.app.state.session_factory
    url = QUEUE + "/RF-early"
    receipt = client.post(url, headers=admin, json=body)
    assert receipt.status_code == 200
    assert client.get(url, headers=admin).json()["data"] == receipt.json()["data"]
    assert client.post(url, headers=admin, json=body).json()["data"] == receipt.json()["data"]
    with sessions.begin() as db:
        db.delete(db.query(Audit).filter_by(action="commerce.refund.membership_review").one())
        order = db.query(CommerceOrder).one()
        user = db.get(User, order.user_id)
        assert user.vip_source_order_no == order.order_no
        original = user.vip_until
    later = request(client, buyer, body["order_no"]).json()["data"]["refund_no"]
    assert approve(client, admin, later).status_code == 409
    with sessions() as db:
        order = db.query(CommerceOrder).one()
        assert db.get(User, order.user_id).vip_until == original
        assert order.refunded_cents == body["amount_cents"]
        assert db.query(CommerceRefund).filter_by(refund_no=later).one().status == "requested"
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 1
        assert db.query(Audit).filter_by(action="commerce.refund.membership_review").count() == 0
