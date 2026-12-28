"""同单历史部分退款。全部使用隔离沙箱，不触发外部退款。"""

import pytest

from app.models import CommerceLedger, CommerceOrder, CommerceRefund
from app.tests.test_refund_integrity import REFUNDS, approve, paid_order
from app.time import utcnow


def partial_history(client, fault=None):
    admin, buyer, body = paid_order(client)
    seed_history(client, fault)
    return admin, buyer, body


def seed_history(client, fault=None):
    with client.app.state.session_factory.begin() as db:
        order = db.query(CommerceOrder).one()
        order.status = "partially_refunded"
        order.refunded_cents = 500 if fault != "total" else 200
        for i, amount in enumerate((200, 300)):
            db.add(
                CommerceRefund(
                    order_id=order.id,
                    user_id=1 if i and fault == "owner" else order.user_id,
                    refund_no=f"partial-{i}",
                    provider_refund_no=f"receipt-{0 if fault == 'duplicate' else i}",
                    status="success",
                    amount_cents=amount,
                    completed_at=None if i and fault == "incomplete" else utcnow(),
                    reason="历史退款",
                )
            )


def details(client, buyer, body):
    response = client.get("/api/v1/commerce/orders/" + body["order_no"], headers=buyer)
    assert response.is_success
    return response.json()["data"]


@pytest.mark.parametrize("fault", ["total", "owner", "duplicate", "incomplete"])
def test_inconsistent_partial_history_blocks_request(client, fault):
    _, buyer, body = partial_history(client, fault)
    assert client.post(REFUNDS, headers=buyer, json=body).status_code == 409
    data = details(client, buyer, body)
    assert data["refund_quote"] == {"state": "review", "amount_cents": None}
    assert len(data["refunds"]) == (1 if fault == "owner" else 2)
    with client.app.state.session_factory() as db:
        assert db.query(CommerceRefund).count() == 2
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0


def test_partial_quote_rechecks_remaining_amount_and_pending(client):
    admin, buyer, body = partial_history(client)
    assert details(client, buyer, body)["refund_quote"] == {
        "state": "available",
        "amount_cents": 1400,
    }
    excess = body | {"amount_cents": 1401}
    assert client.post(REFUNDS, headers=buyer, json=excess).status_code == 400
    result = client.post(REFUNDS, headers=buyer, json=body).json()["data"]
    assert result["amount_cents"] == 1400
    assert details(client, buyer, body)["refund_quote"] == {
        "state": "pending",
        "amount_cents": None,
    }
    assert client.post(REFUNDS, headers=buyer, json=body).status_code == 409
    assert approve(client, admin, result["refund_no"]).status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(CommerceOrder).one().refunded_cents == 500
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0


@pytest.mark.parametrize("evidence", ["completed", "receipt"])
def test_rejected_refund_with_success_evidence_requires_review(client, evidence):
    from app.models import CommercePaymentEvent
    from app.modules.commerce.services import commerce
    from app.tests.test_refund_integrity import payment, submit

    admin, buyer, body = paid_order(client)
    factory = client.app.state.session_factory

    def insert_conflict():
        with factory.begin() as db:
            order = db.query(CommerceOrder).one()
            old = CommerceRefund(
                order_id=order.id,
                user_id=order.user_id,
                refund_no="rejected-before",
                amount_cents=order.amount_cents,
                reason="历史冲突",
                status="rejected",
                completed_at=utcnow() if evidence == "completed" else None,
                provider_refund_no="original",
            )
            db.add(old)
            db.flush()
            if evidence == "receipt":
                db.add(
                    CommercePaymentEvent(
                        provider="refund_difference",
                        event_id=old.refund_no,
                        order_id=order.id,
                        payload=commerce._receipt(order, old, payment(db)),
                    )
                )

    if evidence == "receipt":
        number = submit(client, buyer, body)
    insert_conflict()
    assert details(client, buyer, body)["refund_quote"]["state"] == "review"
    assert client.post(REFUNDS, headers=buyer, json=body).status_code == 409
    if evidence == "receipt":
        assert approve(client, admin, number).status_code == 409
    with factory() as db:
        assert db.query(CommerceOrder).one().refunded_cents == 0
        assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0
