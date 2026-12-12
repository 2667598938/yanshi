import pytest
from app.models import Audit, User
from app.models.operations import CommerceManualLedger
from app.tests.test_operations import h, login, member


@pytest.mark.parametrize("permanent", [True, False])
def test_fixed_term_gift_never_downgrades_history_or_duplicates_fulfillment(client, permanent):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    m = member(client, admin, email="term-gift@example.invalid")
    uid = m["user"]["id"]
    with client.app.state.session_factory() as db:
        db.get(User, uid).vip_permanent = permanent
        db.commit()
    gift = client.post("/api/v1/admin/commerce/manual-orders/gift", headers=admin,
                       json={"user_id": uid, "sku": "vip_monthly", "note": "合成赠送"})
    assert gift.status_code == 200
    order = gift.json()["data"]
    assert order["status"] == "fulfilled" and order["amount_cents"] == 0
    path = "/api/v1/admin/commerce/manual-orders/" + order["order_no"] + "/transition"
    with client.app.state.session_factory() as db:
        assert db.get(User, uid).vip_permanent is permanent
        until = db.get(User, uid).vip_until
        assert until is not None
    assert client.post(path, headers=admin, json={"action": "fulfill"}).status_code == 200
    assert client.post(path, headers=admin, json={"action": "refund", "note": "合成核账"}).status_code == 409
    with client.app.state.session_factory() as db:
        assert db.get(User, uid).vip_permanent is permanent
        assert db.get(User, uid).vip_until == until
        rows = db.query(CommerceManualLedger).filter_by(order_id=order["id"]).all()
        assert [(r.account, r.direction, r.units, r.amount_cents) for r in rows] == [
            ("membership", "credit", 30, 0)
        ]
        assert db.query(Audit).filter_by(detail=order["order_no"], action="admin.commerce.manual.gift").count() == 1
