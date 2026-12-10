"""商业化核心：商品、订单、沙箱履约、幂等、退款与跨用户隔离。"""

from app.tests.conftest import login


def h(token):
    return {"Authorization": "Bearer " + token}


def member(client, admin_headers, email="buyer@test.com"):
    client.post(
        "/api/v1/admin/members",
        headers=admin_headers,
        json={"email": email, "nickname": "购买者", "password": "Friend2028"},
    )
    return login(client, email, "Friend2028")


def test_purchase_disabled_by_default(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    m = member(client, ah)
    mh = h(m["access_token"])
    products = client.get("/api/v1/commerce/products").json()["data"]
    assert products["purchasable"] is False
    assert any(p["sku"] == "vip_monthly" for p in products["items"])
    r = client.post(
        "/api/v1/commerce/orders",
        headers=mh,
        json={"sku": "vip_monthly", "idempotency_key": "disabled-001"},
    )
    assert r.status_code == 403


def test_membership_order_sandbox_fulfill_and_refund(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    m = member(client, ah)
    mh = h(m["access_token"])

    cfg = client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})
    assert cfg.status_code == 200, cfg.text

    payload = {"sku": "vip_monthly", "idempotency_key": "membership-001"}
    first = client.post("/api/v1/commerce/orders", headers=mh, json=payload)
    assert first.status_code == 200, first.text
    order = first.json()["data"]
    assert order["amount_cents"] == 1900 and order["status"] == "pending"
    again = client.post("/api/v1/commerce/orders", headers=mh, json=payload).json()["data"]
    assert again["order_no"] == order["order_no"]
    assert (
        client.post(
            "/api/v1/commerce/orders",
            headers=mh,
            json={"sku": "vip_quarterly", "idempotency_key": "membership-001"},
        ).status_code
        == 409
    )

    pay = client.post(
        f"/api/v1/commerce/orders/{order['order_no']}/pay",
        headers=mh,
        json={"provider": "sandbox"},
    )
    assert pay.status_code == 200, pay.text
    assert pay.json()["data"]["payment_url"].startswith("/orders/")

    paid = client.post(f"/api/v1/commerce/orders/{order['order_no']}/sandbox-pay", headers=mh)
    assert paid.status_code == 200, paid.text
    data = paid.json()["data"]
    assert data["status"] == "fulfilled" and data["fulfillment_status"] == "done"

    status = client.get("/api/v1/vip/status", headers=mh).json()["data"]
    assert status["is_vip"] is True

    # 重复支付回调不得重复加会员天数
    repeat = client.post(f"/api/v1/commerce/orders/{order['order_no']}/sandbox-pay", headers=mh)
    assert repeat.status_code == 200
    assert repeat.json()["data"]["status"] == "fulfilled"
    status2 = client.get("/api/v1/vip/status", headers=mh).json()["data"]
    assert status2["days_left"] == status["days_left"]

    # 其他用户不可读取/退款
    other = member(client, ah, email="other-buyer@test.com")
    oh = h(other["access_token"])
    assert client.get(f"/api/v1/commerce/orders/{order['order_no']}", headers=oh).status_code == 404

    refund = client.post(
        "/api/v1/commerce/refunds",
        headers=mh,
        json={"order_no": order["order_no"], "reason": "误购，申请全额退款"},
    )
    assert refund.status_code == 200, refund.text
    refund_no = refund.json()["data"]["refund_no"]
    reviewed = client.post(
        f"/api/v1/admin/commerce/refunds/{refund_no}/review",
        headers=ah,
        json={"decision": "approve", "note": "测试沙箱退款"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["data"]["status"] == "success"
    assert client.get("/api/v1/vip/status", headers=mh).json()["data"]["is_vip"] is False
    finance = client.get("/api/v1/admin/commerce/finance", headers=ah).json()["data"]
    assert finance["paid_cents"] >= 1900
    assert finance["refunded_cents"] >= 1900


def test_token_product_grants_wallet_and_rejects_after_use(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})
    created = client.post(
        "/api/v1/admin/commerce/products",
        headers=ah,
        json={
            "sku": "token_100k",
            "kind": "token",
            "title": "Token 10万",
            "price_cents": 1000,
            "token_units": 100000,
            "token_valid_days": 365,
        },
    )
    assert created.status_code == 200, created.text
    m = member(client, ah, email="token-buyer@test.com")
    mh = h(m["access_token"])
    order = client.post(
        "/api/v1/commerce/orders",
        headers=mh,
        json={"sku": "token_100k", "idempotency_key": "token-001"},
    ).json()["data"]
    client.post(
        f"/api/v1/commerce/orders/{order['order_no']}/pay", headers=mh, json={"provider": "sandbox"}
    )
    paid = client.post(f"/api/v1/commerce/orders/{order['order_no']}/sandbox-pay", headers=mh)
    assert paid.status_code == 200, paid.text
    # 已消费（这里直接把桶标记为 reserved）后，不得自动全额退款
    from app.models import User
    from app.models.ai import AIWalletBucket, AIWalletEvent

    with client.app.state.session_factory() as db:
        bucket = db.query(AIWalletBucket).filter_by(grant_key=f"commerce:{order['order_no']}").one()
        assert bucket.available == 100000
        user = db.query(User).filter_by(email="token-buyer@test.com").one()
        bucket.reserved = 1
        bucket.available -= 1
        db.add(
            AIWalletEvent(
                bucket_id=bucket.id,
                actor_id=user.id,
                kind="reserve",
                available_delta=-1,
                reserved_delta=1,
            )
        )
        db.commit()
    refund = client.post(
        "/api/v1/commerce/refunds",
        headers=mh,
        json={"order_no": order["order_no"], "reason": "Token 已用，测试人工处理"},
    )
    refund_no = refund.json()["data"]["refund_no"]
    reviewed = client.post(
        f"/api/v1/admin/commerce/refunds/{refund_no}/review",
        headers=ah,
        json={"decision": "approve"},
    )
    assert reviewed.status_code == 409, reviewed.text
    assert "人工" in reviewed.json()["message"]


def _make_paid_sandbox_membership(client, admin_headers, member_headers, key):
    order = client.post(
        "/api/v1/commerce/orders",
        headers=member_headers,
        json={"sku": "vip_monthly", "idempotency_key": key},
    ).json()["data"]
    client.post(
        f"/api/v1/commerce/orders/{order['order_no']}/pay",
        headers=member_headers,
        json={"provider": "sandbox"},
    )
    paid = client.post(
        f"/api/v1/commerce/orders/{order['order_no']}/sandbox-pay", headers=member_headers
    )
    assert paid.status_code == 200, paid.text
    return order


def test_online_wechat_refund_settles_and_revokes_membership(client, monkeypatch):
    from app.models import CommerceOrder, CommercePayment
    from app.services import payment_adapters

    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})
    member_user = member(client, ah, email="online-refund@test.com")
    mh = h(member_user["access_token"])
    order = _make_paid_sandbox_membership(client, ah, mh, "online-refund-001")
    with client.app.state.session_factory() as db:
        row = db.query(CommerceOrder).filter_by(order_no=order["order_no"]).one()
        payment = db.query(CommercePayment).filter_by(order_id=row.id, status="paid").one()
        payment.provider = "wechat"
        payment.provider_trade_no = "420000-refund-1"
        db.commit()

    calls = []

    class FakeAdapter:
        def create_refund(self, order_no, refund_no, amount_cents, total_cents, reason=""):
            calls.append((order_no, refund_no, amount_cents, total_cents))
            return payment_adapters.RefundResult(
                "wechat", refund_no, "5030000001", "success", amount_cents, {}
            )

    monkeypatch.setattr(
        "app.services.commerce.payment_adapters.adapter_for",
        lambda settings, provider: FakeAdapter(),
    )
    refund = client.post(
        "/api/v1/commerce/refunds",
        headers=mh,
        json={"order_no": order["order_no"], "reason": "在线渠道退款"},
    )
    assert refund.status_code == 200, refund.text
    refund_no = refund.json()["data"]["refund_no"]
    reviewed = client.post(
        f"/api/v1/admin/commerce/refunds/{refund_no}/review",
        headers=ah,
        json={"decision": "approve", "note": "渠道退款"},
    )
    assert reviewed.status_code == 200, reviewed.text
    data = reviewed.json()["data"]
    assert data["status"] == "success"
    assert data["provider_refund_no"] == "5030000001"
    assert calls and calls[0][1] == refund_no
    assert client.get("/api/v1/vip/status", headers=mh).json()["data"]["is_vip"] is False


def test_online_alipay_processing_refund_sync_then_settles(client, monkeypatch):
    from app.models import CommerceOrder, CommercePayment
    from app.services import payment_adapters

    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})
    member_user = member(client, ah, email="online-sync@test.com")
    mh = h(member_user["access_token"])
    order = _make_paid_sandbox_membership(client, ah, mh, "online-refund-002")
    with client.app.state.session_factory() as db:
        row = db.query(CommerceOrder).filter_by(order_no=order["order_no"]).one()
        payment = db.query(CommercePayment).filter_by(order_id=row.id, status="paid").one()
        payment.provider = "alipay"
        payment.provider_trade_no = "2026120922009"
        db.commit()

    class FakeAdapter:
        def create_refund(self, order_no, refund_no, amount_cents, total_cents, reason=""):
            return payment_adapters.RefundResult(
                "alipay", refund_no, "2026120922009", "processing", amount_cents, {}
            )

        def query_refund(self, refund_no):
            return payment_adapters.RefundResult(
                "alipay", refund_no, "2026120922009", "success", 1900, {}
            )

    monkeypatch.setattr(
        "app.services.commerce.payment_adapters.adapter_for",
        lambda settings, provider: FakeAdapter(),
    )
    refund = client.post(
        "/api/v1/commerce/refunds",
        headers=mh,
        json={"order_no": order["order_no"], "reason": "异步退款"},
    )
    refund_no = refund.json()["data"]["refund_no"]
    reviewed = client.post(
        f"/api/v1/admin/commerce/refunds/{refund_no}/review",
        headers=ah,
        json={"decision": "approve"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["data"]["status"] == "processing"
    assert client.get("/api/v1/vip/status", headers=mh).json()["data"]["is_vip"] is True

    synced = client.post(f"/api/v1/admin/commerce/refunds/{refund_no}/sync", headers=ah)
    assert synced.status_code == 200, synced.text
    assert synced.json()["data"]["status"] == "success"
    assert client.get("/api/v1/vip/status", headers=mh).json()["data"]["is_vip"] is False


def test_partial_refund_revokes_proportionally_and_settle_is_idempotent(client):
    """半额退款只收回一半天数；同一退款并发重复结算不二次扣；余款退完收回全部。"""
    import threading
    from datetime import timedelta

    from app.models import CommerceLedger, CommerceOrder, CommerceRefund, User
    from app.services import commerce as commerce_service

    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})
    m = member(client, ah, email="partial-refund@test.com")
    mh = h(m["access_token"])
    order = _make_paid_sandbox_membership(client, ah, mh, "partial-refund-001")
    assert order["amount_cents"] == 1900
    with client.app.state.session_factory() as db:
        vip_until_before = db.query(User).filter_by(email="partial-refund@test.com").one().vip_until

    refund = client.post(
        "/api/v1/commerce/refunds",
        headers=mh,
        json={"order_no": order["order_no"], "reason": "半额退款", "amount_cents": 950},
    )
    assert refund.status_code == 200, refund.text
    refund_no = refund.json()["data"]["refund_no"]

    # 同一退款事件并发重复结算：只应收回 15 天、只记一次现金流水。
    barrier = threading.Barrier(2)
    errors = []

    def settle():
        try:
            with client.app.state.session_factory() as db:
                row = db.query(CommerceRefund).filter_by(refund_no=refund_no).one()
                barrier.wait(timeout=10)
                commerce_service._settle_refund_success(db, row, "SBXRF" + refund_no)
        except Exception as exc:  # noqa: BLE001 - 汇总线程异常供断言
            errors.append(exc)

    threads = [threading.Thread(target=settle) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not errors, errors
    with client.app.state.session_factory() as db:
        user = db.query(User).filter_by(email="partial-refund@test.com").one()
        assert vip_until_before - user.vip_until == timedelta(days=15)
        row = db.query(CommerceOrder).filter_by(order_no=order["order_no"]).one()
        assert row.refunded_cents == 950
        assert row.status == "partially_refunded"
        cash = (
            db.query(CommerceLedger)
            .filter_by(order_id=row.id, account="cash", direction="debit")
            .all()
        )
        assert len(cash) == 1 and cash[0].amount_cents == 950
        membership = (
            db.query(CommerceLedger)
            .filter_by(order_id=row.id, account="membership", direction="debit")
            .all()
        )
        assert [entry.units for entry in membership] == [15]
    assert client.get("/api/v1/vip/status", headers=mh).json()["data"]["is_vip"] is True

    # 退剩余一半：只再收回 15 天（累计 30），不重复扣已收回部分。
    refund2 = client.post(
        "/api/v1/commerce/refunds",
        headers=mh,
        json={"order_no": order["order_no"], "reason": "退剩余一半", "amount_cents": 950},
    )
    assert refund2.status_code == 200, refund2.text
    reviewed = client.post(
        f"/api/v1/admin/commerce/refunds/{refund2.json()['data']['refund_no']}/review",
        headers=ah,
        json={"decision": "approve"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["data"]["status"] == "success"
    with client.app.state.session_factory() as db:
        row = db.query(CommerceOrder).filter_by(order_no=order["order_no"]).one()
        assert row.refunded_cents == 1900 and row.status == "refunded"
        membership = (
            db.query(CommerceLedger)
            .filter_by(order_id=row.id, account="membership", direction="debit")
            .order_by(CommerceLedger.id)
            .all()
        )
        assert [entry.units for entry in membership] == [15, 15]
    assert client.get("/api/v1/vip/status", headers=mh).json()["data"]["is_vip"] is False


def test_partial_token_refund_revokes_proportionally(client):
    from app.models.ai import AIWalletBucket

    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})
    created = client.post(
        "/api/v1/admin/commerce/products",
        headers=ah,
        json={
            "sku": "token_partial_100k",
            "kind": "token",
            "title": "Token 10万（部分退款）",
            "price_cents": 1000,
            "token_units": 100000,
            "token_valid_days": 365,
        },
    )
    assert created.status_code == 200, created.text
    m = member(client, ah, email="partial-token@test.com")
    mh = h(m["access_token"])
    order = client.post(
        "/api/v1/commerce/orders",
        headers=mh,
        json={"sku": "token_partial_100k", "idempotency_key": "partial-token-001"},
    ).json()["data"]
    client.post(
        f"/api/v1/commerce/orders/{order['order_no']}/pay", headers=mh, json={"provider": "sandbox"}
    )
    paid = client.post(f"/api/v1/commerce/orders/{order['order_no']}/sandbox-pay", headers=mh)
    assert paid.status_code == 200, paid.text

    for amount, expected_available in ((250, 75000), (750, 0)):
        refund = client.post(
            "/api/v1/commerce/refunds",
            headers=mh,
            json={"order_no": order["order_no"], "reason": "部分退款", "amount_cents": amount},
        )
        assert refund.status_code == 200, refund.text
        reviewed = client.post(
            f"/api/v1/admin/commerce/refunds/{refund.json()['data']['refund_no']}/review",
            headers=ah,
            json={"decision": "approve"},
        )
        assert reviewed.status_code == 200, reviewed.text
        assert reviewed.json()["data"]["status"] == "success"
        with client.app.state.session_factory() as db:
            bucket = (
                db.query(AIWalletBucket).filter_by(grant_key=f"commerce:{order['order_no']}").one()
            )
            assert bucket.available == expected_available
