"""首发公开策略；仅使用隔离数据库和本地模拟验签，不调用服务商。"""

from types import SimpleNamespace

from sqlalchemy import select

from app.models import CommercePayment
from app.services import commerce
from app.services.transient import digest
from app.tests.conftest import login


def test_stage_auth_direct_routes(client):
    settings = client.app.state.settings
    settings.environment = "production"
    settings.auth_email_domains = ""
    settings.auth_channels = "email,wechat,qq,github,phone"
    settings.qq_app_id = settings.qq_app_secret = "fixture"
    q = client.get("/api/v1/config/public").json()["data"]
    assert q["enabled_auth_channels"] == ["email"]
    for path in ("authorize", "callback"):
        for provider in ("qq", "wechat", "github"):
            assert client.get(f"/api/v1/auth/oauth/{provider}/{path}").status_code == 403
    assert (
        client.post("/api/v1/auth/oauth/exchange", json={"ticket": "test-ticket"}).status_code
        == 403
    )
    assert (
        client.post("/api/v1/auth/phone/send-code", json={"phone": "13800000000"}).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": "admin@test.com", "password": "Admin2028"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/auth/email-code", json={"email": "example@test.com", "scene": "login"}
        ).status_code
        == 400
    )
    # QQ 地址到达验证码校验；不发送任何邮件。
    r = client.post("/api/v1/auth/email-login", json={"email": "fixture@qq.com", "code": "000001"})
    assert "验证码" in r.json()["message"]
    email = "fixture@qq.com"

    def code(scene):
        client.app.state.transient.set(f"{scene}-code:" + digest(email), digest("728593"), 300)

    code("register")
    register = {
        "email": email,
        "nickname": "合成账号",
        "password": "SampleFixture7",
        "code": "728593",
        "accepted_terms": True,
        "document_set_id": client.get("/api/v1/legal").json()["data"]["document_set_id"],
    }
    assert client.post("/api/v1/auth/register", json=register).status_code == 200
    assert login(client, email, "SampleFixture7")["access_token"]
    code("login")
    assert (
        client.post("/api/v1/auth/email-login", json={"email": email, "code": "728593"}).status_code
        == 200
    )
    settings.auth_password_only = True
    assert (
        client.post("/api/v1/auth/email-login", json={"email": email, "code": "728593"}).status_code
        == 403
    )


def test_stage_payment_closes_creation_retains_old_payment(client, monkeypatch):
    settings = client.app.state.settings
    h = {"Authorization": "Bearer " + login(client, "admin@test.com", "Admin2028")["access_token"]}
    cfg = "/api/v1/admin/commerce/config"
    assert client.put(cfg, headers=h, json={"payment_mode": "sandbox"}).status_code == 200
    orders = "/api/v1/commerce/orders"
    body = {"sku": "vip_monthly", "idempotency_key": "test-historical"}
    old = client.post(orders, headers=h, json=body).json()["data"]
    n = old["order_no"]
    assert (
        client.post(f"{orders}/{n}/pay", headers=h, json={"provider": "sandbox"}).status_code == 200
    )
    with client.app.state.session_factory() as db:
        payment = db.scalar(select(CommercePayment))
        payment.provider = "wechat"  # historical fixture, no merchant or charge
        db.commit()
    settings.environment = "production"
    settings.commerce_online_enabled = True
    assert client.get("/api/v1/commerce/products").json()["data"]["payment_mode"] == "disabled"
    for mode in ("wechat", "alipay", "sandbox"):
        assert client.put(cfg, headers=h, json={"payment_mode": mode}).status_code == 403
        assert (
            client.post(f"{orders}/{n}/pay", headers=h, json={"provider": mode}).status_code == 403
        )
    assert client.put(cfg, headers=h, json={"payment_mode": "manual"}).status_code == 200
    prod = client.get("/api/v1/commerce/products").json()["data"]
    assert prod["manual_purchasable"] and not prod["purchasable"]
    assert client.post("/api/v1/commerce/manual-orders", headers=h, json=body).status_code == 200
    assert client.post(orders, headers=h, json=body).status_code == 403
    assert client.get(f"{orders}/{n}", headers=h).status_code == 200
    settings.commerce_online_enabled = False
    event = SimpleNamespace(
        order_no="unknown",
        paid=True,
        provider_trade_no="fixture-trade",
        event_id="stage-event",
        amount_cents=1900,
        currency="CNY",
        payload={},
    )
    monkeypatch.setattr(
        commerce.payment_adapters,
        "adapter_for",
        lambda *_: SimpleNamespace(verify_webhook=lambda *_: event),
    )
    hook = "/api/v1/commerce/webhooks/wechat"
    assert client.post(hook, content=b"fixture").status_code == 409
    event.order_no = n
    for _ in range(2):
        assert client.post(hook, content=b"fixture").status_code == 200
    assert client.get(f"{orders}/{n}", headers=h).json()["data"]["fulfillment_status"] == "done"


def test_disabled_development_oauth_rejects_previously_issued_ticket(client):
    settings = client.app.state.settings
    assert settings.environment != "production" and not settings.auth_password_only
    ticket = "synthetic-previous-ticket"
    key = "oauth-ticket:" + digest(ticket)
    client.app.state.transient.set(key, '{"access_token":"fixture"}', 120)
    endpoint = "/api/v1/auth/oauth/exchange"
    assert client.post(endpoint, json={"ticket": ticket}).status_code == 403
    assert client.post(endpoint, json={"ticket": ticket}).status_code == 400
