"""人工交易与运营联系方式：默认人工模式、凭证审核、履约、赠送与退款。"""

from app.models import Attachment
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.tests.conftest import login
from app.tests.test_attachment import upload
from app.tests.test_group_v1 import headers


def h(token):
    return {"Authorization": "Bearer " + token}


def member(client, admin_headers, email="manual@test.com"):
    client.post(
        "/api/v1/admin/members",
        headers=admin_headers,
        json={"email": email, "nickname": "人工买家", "password": "Friend2028"},
    )
    return login(client, email, "Friend2028")


def setup_contact(client, admin_headers):
    r = client.post(
        "/api/v1/admin/operation/contacts",
        headers=admin_headers,
        json={
            "name": "官方微信客服",
            "category": "official_customer",
            "channel": "wechat",
            "account": "yanshi_service",
            "contact_name": "研时小助手",
            "note": "购买会员请备注订单号",
            "service_hours": "每天 9:00-22:00",
            "placements": ["vip", "token", "support"],
            "audience": "all",
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_manual_mode_default_order_contact_snapshot_and_idempotency(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    m = member(client, ah, email="manual-default@test.com")
    mh = h(m["access_token"])
    contact = setup_contact(client, ah)

    products = client.get("/api/v1/commerce/products").json()["data"]
    assert products["payment_mode"] == "manual"
    assert products["manual_purchasable"] is True
    assert products["purchasable"] is False

    payload = {"sku": "vip_monthly", "idempotency_key": "manual-001", "note": "想买月卡"}
    first = client.post("/api/v1/commerce/manual-orders", headers=mh, json=payload)
    assert first.status_code == 200, first.text
    order = first.json()["data"]
    assert order["status"] == "awaiting_contact"
    assert order["contacts"][0]["account"] == "yanshi_service"
    assert contact["id"] == order["contacts"][0]["id"]
    again = client.post("/api/v1/commerce/manual-orders", headers=mh, json=payload).json()["data"]
    assert again["order_no"] == order["order_no"]
    conflict = client.post(
        "/api/v1/commerce/manual-orders",
        headers=mh,
        json={"sku": "vip_quarterly", "idempotency_key": "manual-001"},
    )
    assert conflict.status_code == 409

    other = member(client, ah, email="manual-other@test.com")
    oh = h(other["access_token"])
    assert (
        client.get(f"/api/v1/commerce/manual-orders/{order['order_no']}", headers=oh).status_code
        == 404
    )


def test_contacts_visibility_placement_and_disable(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    m = member(client, ah, email="contact-user@test.com")
    mh = h(m["access_token"])
    contact = setup_contact(client, ah)
    vip = client.get("/api/v1/operation/contacts?placement=vip", headers=mh).json()["data"]
    assert vip and vip[0]["id"] == contact["id"]
    assert client.get("/api/v1/operation/contacts?placement=me", headers=mh).json()["data"] == []

    hidden = client.post(
        "/api/v1/admin/operation/contacts",
        headers=ah,
        json={
            "name": "会员专享群",
            "channel": "group_qr",
            "audience": "vip",
            "placements": ["vip"],
        },
    )
    assert hidden.status_code == 200, hidden.text
    assert (
        len(client.get("/api/v1/operation/contacts?placement=vip", headers=mh).json()["data"]) == 1
    )

    disabled = client.delete(f"/api/v1/admin/operation/contacts/{contact['id']}", headers=ah)
    assert disabled.status_code == 200
    visible = client.get("/api/v1/operation/contacts?placement=vip", headers=mh).json()["data"]
    assert all(item["id"] != contact["id"] for item in visible)


def _proof_attachment(client, user_id):
    with client.app.state.session_factory() as db:
        row = Attachment(
            object_key=f"proof/{user_id}/manual-proof.jpg",
            storage_backend="local",
            uploader_id=user_id,
            biz_type="proof",
            content_type="image/jpeg",
            size_bytes=10,
        )
        db.add(row)
        db.commit()
        return row.object_key


def test_manual_proof_confirm_fulfill_and_finance(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    m = member(client, ah, email="manual-pay@test.com")
    mh = h(m["access_token"])
    setup_contact(client, ah)
    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=mh,
        json={"sku": "vip_monthly", "idempotency_key": "manual-pay-001"},
    ).json()["data"]
    contacted = client.post(
        f"/api/v1/commerce/manual-orders/{order['order_no']}/contacted", headers=mh
    )
    assert contacted.status_code == 200, contacted.text
    assert contacted.json()["data"]["status"] == "awaiting_payment"
    with client.app.state.session_factory() as db:
        from app.models import User

        uid = db.query(User).filter_by(email="manual-pay@test.com").one().id
    key = _proof_attachment(client, uid)
    proof = client.post(
        f"/api/v1/commerce/manual-orders/{order['order_no']}/proof",
        headers=mh,
        json={"proof_keys": [key], "note": "已转账 19 元"},
    )
    assert proof.status_code == 200, proof.text
    assert proof.json()["data"]["status"] == "awaiting_review"

    # 用户凭证不能自动成为收款事实；管理员必须确认。
    assert client.get("/api/v1/vip/status", headers=mh).json()["data"]["is_vip"] is False
    detail = client.get(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}", headers=ah
    ).json()["data"]
    assert detail["proof_urls"][0]["key"] == key
    confirm = client.post(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
        headers=ah,
        json={"action": "confirm", "note": "微信收款已核对"},
    )
    assert confirm.status_code == 200, confirm.text
    assert confirm.json()["data"]["status"] == "confirmed"
    fulfilled = client.post(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
        headers=ah,
        json={"action": "fulfill"},
    )
    assert fulfilled.status_code == 200, fulfilled.text
    assert fulfilled.json()["data"]["status"] == "fulfilled"
    assert client.get("/api/v1/vip/status", headers=mh).json()["data"]["is_vip"] is True
    finance = client.get("/api/v1/admin/commerce/manual-orders", headers=ah).json()["data"]
    assert finance[0]["amount_cents"] == 1900

    # 幂等：重复履约不重复加天数。
    before = client.get("/api/v1/vip/status", headers=mh).json()["data"]["days_left"]
    again = client.post(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
        headers=ah,
        json={"action": "fulfill"},
    )
    assert again.status_code == 200
    after = client.get("/api/v1/vip/status", headers=mh).json()["data"]["days_left"]
    assert after == before


def test_manual_gift_is_not_revenue_and_token_refund_requires_unused(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    member(client, ah, email="gift-user@test.com")
    with client.app.state.session_factory() as db:
        from app.models import User

        uid = db.query(User).filter_by(email="gift-user@test.com").one().id
    gift = client.post(
        "/api/v1/admin/commerce/manual-orders/gift",
        headers=ah,
        json={"user_id": uid, "sku": "vip_monthly", "note": "活动赠送"},
    )
    assert gift.status_code == 200, gift.text
    data = gift.json()["data"]
    assert data["source"] == "gift" and data["amount_cents"] == 0
    assert data["status"] == "fulfilled"
    with client.app.state.session_factory() as db:
        cash = db.query(CommerceManualLedger).filter_by(order_id=data["id"], account="cash").all()
        assert cash == []
        order = db.query(CommerceManualOrder).filter_by(order_no=data["order_no"]).one()
        assert order.source == "gift"


def test_manual_token_fulfill_and_unused_refund(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    created = client.post(
        "/api/v1/admin/commerce/products",
        headers=ah,
        json={
            "sku": "manual_token_50k",
            "kind": "token",
            "title": "人工 Token 5万",
            "price_cents": 500,
            "token_units": 50000,
            "token_valid_days": 365,
        },
    )
    assert created.status_code == 200, created.text
    m = member(client, ah, email="manual-token@test.com")
    mh = h(m["access_token"])
    setup_contact(client, ah)
    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=mh,
        json={"sku": "manual_token_50k", "idempotency_key": "manual-token-001"},
    ).json()["data"]
    with client.app.state.session_factory() as db:
        from app.models import User

        uid = db.query(User).filter_by(email="manual-token@test.com").one().id
    key = _proof_attachment(client, uid)
    assert (
        client.post(
            f"/api/v1/commerce/manual-orders/{order['order_no']}/proof",
            headers=mh,
            json={"proof_keys": [key]},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
            headers=ah,
            json={"action": "confirm"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
            headers=ah,
            json={"action": "fulfill"},
        ).status_code
        == 200
    )
    from app.models.ai import AIWalletBucket

    with client.app.state.session_factory() as db:
        bucket = db.query(AIWalletBucket).filter_by(grant_key=f"manual:{order['order_no']}").one()
        assert bucket.available == 50000
    refunded = client.post(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
        headers=ah,
        json={"action": "refund", "note": "未使用全额退款"},
    )
    assert refunded.status_code == 200, refunded.text
    assert refunded.json()["data"]["status"] == "refunded"
    with client.app.state.session_factory() as db:
        bucket = db.query(AIWalletBucket).filter_by(grant_key=f"manual:{order['order_no']}").one()
        assert bucket.available == 0
        cash = (
            db.query(CommerceManualLedger)
            .filter_by(order_id=order["id"], account="cash", direction="debit")
            .one()
        )
        assert cash.amount_cents == 500


def test_admin_can_create_dynamic_membership_plan_with_metadata(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    created = client.post(
        "/api/v1/admin/commerce/products",
        headers=ah,
        json={
            "sku": "vip_student_annual",
            "kind": "membership",
            "title": "研时 VIP 学生年卡",
            "price_cents": 99,
            "original_price_cents": 149,
            "days": 365,
            "level": "vip_student",
            "badge": "学生专享",
            "perks": ["AI 不限量", "资料区全解锁"],
            "featured": True,
            "purchase_limit_per_user": 1,
            "audience": "all",
        },
    )
    assert created.status_code == 200, created.text
    product = created.json()["data"]
    assert product["original_price_cents"] == 149
    assert product["level"] == "vip_student"
    assert product["badge"] == "学生专享"
    assert product["perks"] == ["AI 不限量", "资料区全解锁"]
    assert product["featured"] is True
    assert product["purchase_limit_per_user"] == 1


def test_manual_order_and_ticket_proof_stay_private_after_vip_grant(client):
    admin = headers(client)
    owner = h(member(client, admin, "proof-owner@test.invalid")["access_token"])
    peer = h(member(client, admin, "proof-peer@test.invalid")["access_token"])
    peer_id = client.get("/api/v1/auth/me", headers=peer).json()["data"]["id"]
    setup_contact(client, admin)
    orders = "/api/v1/commerce/manual-orders"
    tickets = "/api/v1/support/tickets"
    view = "/api/v1/attachments/view"

    def create_order(actor):
        response = client.post(
            orders, headers=actor, json={"sku": "vip_monthly", "idempotency_key": "manual-proof"}
        )
        assert response.status_code == 200
        return response.json()["data"]["order_no"]

    mine, other = create_order(owner), create_order(peer)
    assert mine != other
    key = upload(client, "/api/v1/attachments/image", owner, "proof").json()["data"]["key"]
    proof = {"proof_keys": [key], "note": "模拟附件"}
    response = client.post(f"{orders}/{mine}/proof", headers=owner, json=proof)
    assert response.json()["data"]["status"] == "awaiting_review"
    question = {
        "category": "payment",
        "subject": "凭证查询",
        "description": "验证合成测试附件的可见范围",
        "attachment_keys": [key],
    }
    ticket = client.post(tickets, headers=owner, json=question).json()["data"]["ticket_no"]
    admin_ticket = f"/api/v1/admin/support/tickets/{ticket}"
    note = "内部核验标记"
    posted = client.post(
        admin_ticket + "/messages", headers=admin, json={"body": note, "internal": True}
    )
    assert posted.status_code == 200
    assert note in client.get(admin_ticket, headers=admin).text
    own_ticket = client.get(f"{tickets}/{ticket}", headers=owner)
    assert own_ticket.status_code == 200 and key in own_ticket.text and note not in own_ticket.text
    for actor in (admin, owner):
        assert client.get(view, headers=actor, params={"key": key}).status_code == 200
    assert client.get(view, params={"key": key}).status_code == 401
    admin_order = f"/api/v1/admin/commerce/manual-orders/{mine}"
    assert key in client.get(admin_order, headers=admin).text

    for vip in (False, True):
        if vip:
            grant = client.put(
                f"/api/v1/admin/members/{peer_id}",
                headers=admin,
                json={"vip_action": "grant", "vip_days": 1, "note": "会员隔离检查"},
            )
            assert grant.status_code == 200
        assert client.get("/api/v1/vip/status", headers=peer).json()["data"]["is_vip"] is vip
        assert client.get(admin_order, headers=peer).status_code == 403
        assert client.get(f"{orders}/{mine}", headers=peer).status_code == 404
        assert client.get(f"{tickets}/{ticket}", headers=peer).status_code == 404
        denied = client.get(view, headers=peer, params={"key": key})
        assert denied.status_code == 404 and denied.json()["code"] == 40401
        assert key not in denied.text and denied.json().get("data") is None
        assert client.post(f"{orders}/{other}/proof", headers=peer, json=proof).status_code == 403
        assert client.post(tickets, headers=peer, json=question).status_code == 403
        for endpoint in (orders, tickets):
            listing = client.get(endpoint, headers=peer)
            assert listing.status_code == 200
            assert all(value not in listing.text for value in (key, mine, ticket))
        unchanged = client.get(f"{orders}/{other}", headers=peer).json()["data"]
        assert unchanged["proof_keys"] == [] and unchanged["status"] == "awaiting_contact"
    assert client.get("/api/v1/vip/status", headers=owner).json()["data"]["is_vip"] is False
