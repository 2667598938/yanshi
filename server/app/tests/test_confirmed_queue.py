"""Regression coverage for confirmed manual orders awaiting fulfillment."""

from datetime import timedelta

from app.models.operations import CommerceManualOrder
from app.routers import admin as dashboard
from app.tests.test_help import admin_headers
from app.tests.test_operations import _proof_attachment, h, manual_action, member, setup_contact
from app.time import utcnow


def test_manual_queue_keeps_confirmed_until_fulfillment(client, monkeypatch):
    ah = admin_headers(client)
    uh = h(member(client, ah)["access_token"])
    setup_contact(client, ah)
    now = utcnow()
    monkeypatch.setattr(dashboard, "utcnow", lambda: now)
    admin_path = "/api/v1/admin/commerce/manual-orders"
    path = "/api/v1/commerce/manual-orders"

    def create(key):
        response = client.post(
            path, headers=uh, json={"sku": "vip_monthly", "idempotency_key": key}
        )
        assert response.is_success
        return response.json()["data"]["order_no"]

    def queue(total):
        overview = client.get("/api/v1/admin/overview", headers=ah).json()["data"]
        assert overview["manual_awaiting"] == total
        return client.get("/api/v1/admin/cockpit", headers=ah).json()["data"]["queues"]["manual"]

    number = create("confirmed-to-fulfill")
    with client.app.state.session_factory() as db:
        row = db.query(CommerceManualOrder).filter_by(order_no=number).one()
        row.created_at = now - timedelta(days=2)
        uid = row.user_id
        db.commit()
    key = _proof_attachment(client, uid)
    assert client.post(f"{path}/{number}/proof", headers=uh, json={"proof_keys": [key]}).is_success
    assert queue(1)["awaiting_review"] == 1
    transition = f"{admin_path}/{number}/transition"
    assert client.post(
        transition,
        headers=ah,
        json=manual_action(client.get(f"{path}/{number}", headers=uh).json()["data"]),
    ).is_success
    with client.app.state.session_factory() as db:
        row = db.query(CommerceManualOrder).filter_by(order_no=number).one()
        row.confirmed_at = now - timedelta(minutes=17)
        db.commit()
    pending = queue(1)
    assert pending["awaiting_review"] == 0 and pending["confirmed"] == 1
    assert pending["oldest_minutes"] == 17
    filtered = client.get(admin_path, headers=ah, params={"status": "confirmed"})
    assert [x["order_no"] for x in filtered.json()["data"]] == [number]
    assert client.get(f"{admin_path}/{number}", headers=ah).json()["data"]["status"] == "confirmed"

    with client.app.state.session_factory() as db:
        row = db.query(CommerceManualOrder).filter_by(order_no=number).one()
        row.confirmed_at = None
        db.commit()
    assert queue(1)["oldest_minutes"] == 2 * 24 * 60
    with client.app.state.session_factory() as db:
        row = db.query(CommerceManualOrder).filter_by(order_no=number).one()
        row.confirmed_at = now - timedelta(minutes=17)
        db.commit()

    other = create("older-contact")
    with client.app.state.session_factory() as db:
        row = db.query(CommerceManualOrder).filter_by(order_no=other).one()
        row.created_at = now - timedelta(minutes=30)
        db.commit()
    assert queue(2)["oldest_minutes"] == 30
    assert client.post(transition, headers=ah, json={"action": "fulfill"}).is_success
    assert queue(1)["confirmed"] == 0
    assert client.post(f"{path}/{other}/cancel", headers=uh).is_success
    assert queue(0)["oldest_minutes"] == 0
