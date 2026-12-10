"""全盘审计高严重度修复回归（后端 A 组）。"""

from sqlalchemy import select

from app.models import Audit, Invite, User, UserAuth
from app.services.transient import digest
from app.tests.conftest import login


def h(token):
    return {"Authorization": "Bearer " + token}


def _admin(client):
    return h(login(client, "admin@test.com", "Admin2028")["access_token"])


def _member(client, ah, email):
    row = client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": email, "nickname": "测试成员", "password": "Friend2028"},
    ).json()["data"]
    return row, h(login(client, email, "Friend2028")["access_token"])


def test_phone_login_cannot_bypass_ban_via_unbound_phone(client):
    ah = _admin(client)
    member, _ = _member(client, ah, "banned-phone@test.com")
    sessions = client.app.state.session_factory
    with sessions() as db:
        user = db.get(User, member["id"])
        user.phone = "13800138001"
        user.status = "banned"
        db.commit()
    client.app.state.settings.auth_channels = "email,phone"
    store = client.app.state.transient
    store.set("phone-code:" + digest("13800138001"), digest("123456"), 300)
    resp = client.post(
        "/api/v1/auth/phone/verify-code",
        json={"phone": "13800138001", "code": "123456", "accepted_terms": True},
    )
    assert resp.status_code == 403, resp.text
    with sessions() as db:
        # 不得为封禁账号新建 phone 绑定。
        assert db.scalar(select(UserAuth).where(UserAuth.user_id == member["id"])) is None


def test_invite_code_plaintext_only_returned_once_and_audit_masked(client):
    ah = _admin(client)
    _, mh = _member(client, ah, "invite-mask@test.com")
    created = client.post(
        "/api/v1/admin/invites", headers=ah, json={"remark": "VIP", "vip_days": 30}
    ).json()["data"]
    code = created["code"]
    assert "*" not in code and len(code) == 8

    listed = client.get("/api/v1/admin/invites", headers=ah).json()["data"]
    row = next(item for item in listed if item["id"] == created["id"])
    assert row["code"] == "******" + code[-2:]
    assert code not in str(listed)

    sessions = client.app.state.session_factory
    with sessions() as db:
        invite = db.get(Invite, created["id"])
        assert invite.hint == "******" + code[-2:]
        assert invite.code_hash == digest(code.upper())

    redeemed = client.post("/api/v1/vip/redeem", headers=mh, json={"code": code})
    assert redeemed.status_code == 200, redeemed.text
    with sessions() as db:
        audit = db.scalar(select(Audit).where(Audit.action == "vip.redeem"))
        assert audit is not None
        assert code not in audit.detail
        assert audit.detail == f"invite#{created['id']} +30d"


def test_vip_redeem_rate_limited(client):
    ah = _admin(client)
    _, mh = _member(client, ah, "redeem-limit@test.com")
    statuses = [
        client.post("/api/v1/vip/redeem", headers=mh, json={"code": "NOPE0000"}).status_code
        for _ in range(12)
    ]
    assert 429 in statuses


def _ai_fixture_rows(client):
    """建连接/模型/run 最小行，返回 (sessions, owner_id, other_id, model_id, run_id)。"""
    from datetime import timedelta

    from app.models.ai import AIPlatformConnection, AIPlatformModel, AIWalletRun
    from app.time import utcnow

    ah = _admin(client)
    owner, _ = _member(client, ah, "ai-owner@test.com")
    other, _ = _member(client, ah, "ai-other@test.com")
    sessions = client.app.state.session_factory
    with sessions() as db:
        db.add(
            AIPlatformConnection(
                id="conn-a",
                name="A",
                protocol="openai",
                base_url="https://api.example.com/v1",
                key_cipher="x",
                enabled=True,
            )
        )
        db.add(
            AIPlatformConnection(
                id="conn-b",
                name="B",
                protocol="openai",
                base_url="https://api2.example.com/v1",
                key_cipher="x",
                enabled=True,
            )
        )
        db.add(
            AIPlatformModel(
                id="model-a",
                connection_id="conn-a",
                provider_model_id="m1",
                name="M1",
                capabilities=["text"],
                verified_capabilities=["text"],
                status="published",
                access="all",
            )
        )
        db.add(
            AIWalletRun(
                id="run-a",
                user_id=owner["id"],
                model_id="model-a",
                request_key="k1",
                request_hash="h",
                policy={"version": "v", "input_units": 1, "output_units": 1, "max_output": 8},
                allocation=[],
                quoted_max=10,
                state="reserved",
                expires_at=utcnow() + timedelta(seconds=60),
            )
        )
        db.commit()
    return sessions, owner["id"], other["id"], "model-a", "run-a"


def test_my_data_rooms_do_not_leak_invite_code(client):
    import json

    from app.services import ai_agent

    sessions = client.app.state.session_factory
    with sessions() as db:
        result = ai_agent.my_data(db, 1, ["rooms"], 10)
    assert "TEST01" not in json.dumps(result)
    assert all("code" not in room for room in result["sections"]["rooms"]["items"])


def test_free_budget_released_reservation_cannot_dispatch(client):
    from app.models.ai import AIFreeReservation, AIWalletRun
    from app.services import ai_free_budget
    from app.time import utcnow

    sessions, owner_id, _, model_id, run_id = _ai_fixture_rows(client)
    with sessions() as db:
        db.add(
            AIFreeReservation(
                run_id=run_id,
                day=utcnow().date().isoformat(),
                user_id=owner_id,
                connection_id="conn-a",
                model_id=model_id,
                currency="CNY",
                token_ceiling=10,
                cost_ceiling_minor=10,
                state="released",
            )
        )
        db.commit()
        run = db.get(AIWalletRun, run_id)
        assert ai_free_budget.can_dispatch(db, run, utcnow()) is False


def test_claim_dispatch_checks_run_ownership(client):
    from app.services import ai_wallet

    sessions, owner_id, other_id, _, run_id = _ai_fixture_rows(client)
    with sessions() as db:
        assert ai_wallet.claim_dispatch(db, other_id, run_id) is None
        assert ai_wallet.claim_dispatch(db, owner_id, "no-such-run") is None
        claimed = ai_wallet.claim_dispatch(db, owner_id, run_id)
        assert claimed is not None and claimed.dispatched_at is not None


def test_negative_published_price_rejected(client):
    import pytest

    from app.errors import ApiError
    from app.models.ai import AIPlatformModel
    from app.services import ai_wallet

    sessions, _, _, model_id, _ = _ai_fixture_rows(client)
    with sessions() as db:
        model = db.get(AIPlatformModel, model_id)
        model.user_credit_pricing = {
            "published": {
                "version": "v1",
                "input_units_per_million": -5,
                "output_units_per_million": 10,
                "max_output": 100,
            }
        }
        db.commit()
        with pytest.raises(ApiError):
            ai_wallet._policy_for_model(model, 100)
    with pytest.raises(ApiError):
        ai_wallet._credit_cost({"input_units": -1, "output_units": 1}, 10, 10)


def test_registry_identity_change_clears_verified_and_unpublishes(client):
    from pydantic import BaseModel

    from app.models.ai import AIPlatformModel
    from app.services import ai_model_registry

    class Patch(BaseModel):
        connection_id: str

    sessions, owner_id, _, model_id, _ = _ai_fixture_rows(client)
    with sessions() as db:
        view = ai_model_registry.update(db, owner_id, model_id, Patch(connection_id="conn-b"))
        assert view["verified_capabilities"] == []
        assert view["status"] == "draft"
        row = db.get(AIPlatformModel, model_id)
        assert row.connection_id == "conn-b"


def _sandbox_product(client, ah, sku, **extra):
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})
    body = {
        "sku": sku,
        "kind": "membership",
        "title": "测试会员",
        "price_cents": 1000,
        "days": 30,
        **extra,
    }
    resp = client.post("/api/v1/admin/commerce/products", headers=ah, json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def test_online_order_enforces_audience_and_purchase_limit(client):
    ah = _admin(client)
    _, mh = _member(client, ah, "limit-buyer@test.com")
    _sandbox_product(client, ah, "limit_one", purchase_limit_per_user=1)
    first = client.post(
        "/api/v1/commerce/orders",
        headers=mh,
        json={"sku": "limit_one", "idempotency_key": "limit-0001"},
    )
    assert first.status_code == 200, first.text
    second = client.post(
        "/api/v1/commerce/orders",
        headers=mh,
        json={"sku": "limit_one", "idempotency_key": "limit-0002"},
    )
    assert second.status_code == 409, second.text

    # 新注册用户不满足 existing_user audience。
    _sandbox_product(client, ah, "existing_only", audience="existing_user")
    blocked = client.post(
        "/api/v1/commerce/orders",
        headers=mh,
        json={"sku": "existing_only", "idempotency_key": "limit-0003"},
    )
    assert blocked.status_code == 403, blocked.text


def test_mark_paid_event_binding_and_duplicate_payment(client):
    import pytest

    from app.errors import ApiError
    from app.services import commerce

    ah = _admin(client)
    _, mh = _member(client, ah, "dup-pay@test.com")
    _sandbox_product(client, ah, "dup_sku")
    orders = []
    for key in ("dup-00001", "dup-00002"):
        resp = client.post(
            "/api/v1/commerce/orders", headers=mh, json={"sku": "dup_sku", "idempotency_key": key}
        )
        assert resp.status_code == 200, resp.text
        orders.append(resp.json()["data"]["order_no"])
    sessions = client.app.state.session_factory
    settings = client.app.state.settings
    with sessions() as db:
        commerce.mark_paid(
            db,
            settings,
            provider="sandbox",
            order_no=orders[0],
            provider_trade_no="TRADE-1",
            event_id="evt-1",
            amount_cents=1000,
            currency="CNY",
            payload={},
        )
        # 同一事件重放到另一订单：拒绝。
        with pytest.raises(ApiError):
            commerce.mark_paid(
                db,
                settings,
                provider="sandbox",
                order_no=orders[1],
                provider_trade_no="TRADE-1",
                event_id="evt-1",
                amount_cents=1000,
                currency="CNY",
                payload={},
            )
        db.rollback()
        # 已支付订单的第二笔不同流水：拒绝，不重复履约。
        with pytest.raises(ApiError):
            commerce.mark_paid(
                db,
                settings,
                provider="sandbox",
                order_no=orders[0],
                provider_trade_no="TRADE-2",
                event_id="evt-2",
                amount_cents=1000,
                currency="CNY",
                payload={},
            )
        db.rollback()
        # 同一流水重复通知：幂等成功。
        again = commerce.mark_paid(
            db,
            settings,
            provider="sandbox",
            order_no=orders[0],
            provider_trade_no="TRADE-1",
            event_id="evt-3",
            amount_cents=1000,
            currency="CNY",
            payload={},
        )
        assert again.fulfillment_status == "done"


def test_coupon_consume_failure_blocks_fulfillment(client):
    import pytest
    from sqlalchemy import select as sa_select

    from app.errors import ApiError
    from app.models import CommerceOrder, User
    from app.services import commerce

    ah = _admin(client)
    member, mh = _member(client, ah, "coupon-block@test.com")
    _sandbox_product(client, ah, "coupon_sku")
    resp = client.post(
        "/api/v1/commerce/orders",
        headers=mh,
        json={"sku": "coupon_sku", "idempotency_key": "coupon-001"},
    )
    order_no = resp.json()["data"]["order_no"]
    sessions = client.app.state.session_factory
    with sessions() as db:
        from app.models.marketing import MarketingCoupon

        coupon_row = MarketingCoupon(
            user_id=member["id"], code="BLOCKED1", kind="discount", value={}, status="active"
        )
        db.add(coupon_row)
        db.flush()
        order = db.scalar(sa_select(CommerceOrder).where(CommerceOrder.order_no == order_no))
        # 模拟带券订单但券已不在本单锁定状态（active，未 locked 到本单）。
        order.coupon_id = coupon_row.id
        order.discount_cents = 100
        order.payment_status = "paid"
        order.status = "paid"
        db.commit()
        with pytest.raises(ApiError):
            commerce._fulfill(db, order)
        db.rollback()
        user = db.get(User, member["id"])
        assert user.vip_until is None
        db.refresh(order)
        assert order.fulfillment_status != "done"


def test_refund_review_rejects_unknown_decision_and_missing_payment(client):
    import pytest
    from sqlalchemy import select as sa_select

    from app.errors import ApiError
    from app.models import CommerceOrder, CommerceRefund, User
    from app.services import commerce

    ah = _admin(client)
    member, mh = _member(client, ah, "refund-decision@test.com")
    _sandbox_product(client, ah, "refund_sku")
    resp = client.post(
        "/api/v1/commerce/orders",
        headers=mh,
        json={"sku": "refund_sku", "idempotency_key": "refund-001"},
    )
    order_no = resp.json()["data"]["order_no"]
    paid = client.post(f"/api/v1/commerce/orders/{order_no}/sandbox-pay", headers=mh)
    assert paid.status_code == 200, paid.text
    refund = client.post(
        "/api/v1/commerce/refunds",
        headers=mh,
        json={"order_no": order_no, "reason": "测试退款决定校验"},
    )
    assert refund.status_code == 200, refund.text
    refund_no = refund.json()["data"]["refund_no"]
    sessions = client.app.state.session_factory
    settings = client.app.state.settings
    with sessions() as db:
        admin = db.scalar(sa_select(User).where(User.email == "admin@test.com"))
        with pytest.raises(ApiError):
            commerce.review_refund(db, settings, admin, refund_no, "approved-please")
        db.rollback()
        row = db.scalar(sa_select(CommerceRefund).where(CommerceRefund.refund_no == refund_no))
        assert row.status == "requested"
        # 删除已支付流水后 approve 不得按沙箱结算。
        from app.models import CommercePayment

        order = db.scalar(sa_select(CommerceOrder).where(CommerceOrder.order_no == order_no))
        for payment in db.scalars(
            sa_select(CommercePayment).where(CommercePayment.order_id == order.id)
        ):
            db.delete(payment)
        db.commit()
        with pytest.raises(ApiError):
            commerce.review_refund(db, settings, admin, refund_no, "approve")
        db.rollback()
        db.refresh(row)
        assert row.status == "requested"
    assert member["id"]


def test_presigned_url_validates_key_prefix_ownership(client, monkeypatch):
    import pytest

    from app.errors import ApiError
    from app.services.image_storage import ImageStorage

    storage = ImageStorage(client.app.state.settings)
    key = "avatar/7/" + "a" * 32 + ".jpg"
    with pytest.raises(ApiError):
        storage.presigned_url("../../etc/passwd", biz_type="avatar", owner_id=7)
    with pytest.raises(ApiError):
        storage.presigned_url(key, biz_type="avatar", owner_id=8)
    with pytest.raises(ApiError):
        storage.presigned_url(key, biz_type="mistake", owner_id=7)
    with pytest.raises(ApiError):
        storage.presigned_url("avatar/7/secret.txt", biz_type="avatar", owner_id=7)

    class FakeS3:
        def generate_presigned_url(self, op, Params, ExpiresIn):
            return f"https://signed.example/{Params['Key']}"

        def close(self):
            pass

    monkeypatch.setattr(storage, "_s3_client", lambda: FakeS3())
    assert storage.presigned_url(key, biz_type="avatar", owner_id=7).endswith(key)


def test_outbound_pinned_target_resolves_once_and_pins_ip(monkeypatch):
    import socket

    import pytest

    from app.config import Settings
    from app.errors import ApiError
    from app.services.outbound import pinned_target, validate_ai_base

    settings = Settings(_env_file=None, environment="production")
    calls = []

    def rebinding_dns(host, port, *args, **kwargs):
        calls.append(host)
        # 第一次解析公网、第二次私网：钉 IP 后不应有第二次解析。
        ip = "93.184.216.34" if len(calls) == 1 else "127.0.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    monkeypatch.setattr(socket, "getaddrinfo", rebinding_dns)
    pinned, host_header, sni = pinned_target(settings, "https://gateway.example.com/v1/models")
    assert pinned == "https://93.184.216.34/v1/models"
    assert host_header == "gateway.example.com"
    assert sni == "gateway.example.com"
    assert len(calls) == 1

    def private_dns(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", port))]

    monkeypatch.setattr(socket, "getaddrinfo", private_dns)
    with pytest.raises(ApiError):
        pinned_target(settings, "https://gateway.example.com/v1")
    with pytest.raises(ApiError):
        validate_ai_base(settings, "https://gateway.example.com/v1")


def test_payment_http_disables_trust_env(monkeypatch):
    from app.services import payment_adapters

    captured = {}

    class FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, **kwargs):
            return ("posted", url)

        def get(self, url, **kwargs):
            return ("got", url)

    monkeypatch.setattr(payment_adapters.httpx, "Client", FakeClient)
    assert payment_adapters._http_post(None, "https://pay.example/x") == (
        "posted",
        "https://pay.example/x",
    )
    assert captured == {"trust_env": False}
    captured.clear()
    assert payment_adapters._http_get(None, "https://pay.example/y")[0] == "got"
    assert captured == {"trust_env": False}
