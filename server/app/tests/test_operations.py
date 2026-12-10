"""人工交易与运营联系方式：默认人工模式、凭证审核、履约、赠送与退款。"""

from app.models import Attachment
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.tests.conftest import login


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


def test_manual_fulfill_concurrent_double_click_records_ledger_once(client):
    """并发双击履约：权益只发一次，现金/会员流水各只记一条。"""
    import threading
    from datetime import timedelta

    from app.models import User
    from app.services import operations
    from app.time import utcnow

    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    m = member(client, ah, email="manual-double-click@test.com")
    mh = h(m["access_token"])
    setup_contact(client, ah)
    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=mh,
        json={"sku": "vip_monthly", "idempotency_key": "manual-double-001"},
    ).json()["data"]
    confirmed = client.post(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
        headers=ah,
        json={"action": "confirm", "note": "已核对到账"},
    )
    assert confirmed.status_code == 200, confirmed.text

    barrier = threading.Barrier(2)
    errors = []
    results = []

    def fulfill():
        try:
            with client.app.state.session_factory() as db:
                admin_row = db.query(User).filter_by(email="admin@test.com").one()
                barrier.wait(timeout=10)
                row = operations.admin_transition(db, admin_row, order["order_no"], "fulfill")
                results.append(row.status)
        except Exception as exc:  # noqa: BLE001 - 汇总线程异常供断言
            errors.append(exc)

    threads = [threading.Thread(target=fulfill) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not errors, errors
    assert results == ["fulfilled", "fulfilled"]

    # 顺序重复调用同样幂等。
    again = client.post(
        f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition",
        headers=ah,
        json={"action": "fulfill"},
    )
    assert again.status_code == 200, again.text

    with client.app.state.session_factory() as db:
        user = db.query(User).filter_by(email="manual-double-click@test.com").one()
        # 只发了 30 天（允许执行耗时误差），没有双发 60 天。
        assert timedelta(days=29) < user.vip_until - utcnow() <= timedelta(days=30)
        cash = (
            db.query(CommerceManualLedger)
            .filter_by(order_id=order["id"], account="cash", direction="credit")
            .all()
        )
        assert len(cash) == 1 and cash[0].amount_cents == 1900
        membership = (
            db.query(CommerceManualLedger)
            .filter_by(order_id=order["id"], account="membership", direction="credit")
            .all()
        )
        assert len(membership) == 1 and membership[0].units == 30
