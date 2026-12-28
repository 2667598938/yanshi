"""原单查单。模拟丢失微信下单响应，查询走真实签名校验，不访问商户。"""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from sqlalchemy import select

from app.models import CommerceLedger, CommerceOrder, CommercePayment, MarketingCoupon
from app.services import commerce, payment_adapters
from app.tests.test_checkout import ADMIN
from app.tests.test_order_coupons import coupon_status
from app.tests.test_order_recovery import setup
from app.tests.test_payment_adapters import pem_pair, signed_response, wechat_settings


@pytest.fixture
def interrupted(client, monkeypatch):
    admin, user, code, url = setup(client)
    no = url.rsplit("/", 1)[1]
    private, public = pem_pair()
    settings = client.app.state.settings
    for name, value in vars(wechat_settings(public)).items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(settings, "commerce_online_enabled", True)
    assert client.put(ADMIN + "config", headers=admin, json={"payment_mode": "wechat"}).is_success

    def lose_response(path, *, content, **kwargs):
        assert path.endswith("/transactions/native")
        assert json.loads(content)["out_trade_no"] == no
        # 独立连接在渠道受理之前就应看见原单和不可超时释放的券。
        with client.app.state.session_factory() as db:
            payment = db.scalars(select(CommercePayment)).one()
            assert payment.provider_trade_no == no and payment.status == "pending"
            assert db.get(CommerceOrder, payment.order_id).payment_status == "processing"
            ticket = db.scalar(select(MarketingCoupon).where(MarketingCoupon.code == code))
            assert ticket.locked_ref == no and ticket.locked_until is None
        raise httpx.ReadTimeout("lost response")

    create = Mock(side_effect=lose_response)
    query = Mock()
    monkeypatch.setattr(httpx, "post", create)
    monkeypatch.setattr(httpx, "get", query)
    assert client.post(url + "/pay", headers=user, json={"provider": "wechat"}).status_code == 503
    data = dict(
        mchid=settings.wechat_pay_mch_id,
        appid=settings.wechat_pay_app_id,
        out_trade_no=no,
        transaction_id="4200000000001",
        trade_state="SUCCESS",
        amount={"total": 1520, "currency": "CNY"},
    )

    def response(**changes):
        return signed_response(private, 200, json=data | changes)

    query.return_value = response()
    yield SimpleNamespace(
        admin=admin,
        user=user,
        code=code,
        url=url,
        no=no,
        query=query,
        response=response,
        sync=lambda: client.post(url + "/sync-payment", headers=user),
    )
    create.assert_called_once()


def assert_delivered_once(client, p):
    assert coupon_status(client, p.user, p.code)["status"] == "used"
    with client.app.state.session_factory() as db:
        pay = db.scalars(select(CommercePayment)).one()
        assert pay.status == "paid" and pay.provider_trade_no == "4200000000001"
        assert sorted(db.scalars(select(CommerceLedger.account))) == ["cash", "membership"]
        assert db.get(CommerceOrder, pay.order_id).status == "fulfilled"


def test_query_uses_owner_and_original_channel_after_pause(client, interrupted, monkeypatch):
    p = interrupted
    assert client.post(p.url + "/sync-payment", headers=p.admin).status_code == 404
    p.query.assert_not_called()
    assert client.put(
        ADMIN + "config", headers=p.admin, json={"payment_mode": "disabled"}
    ).is_success
    monkeypatch.setattr(client.app.state.settings, "commerce_online_enabled", False)
    for _ in range(2):
        data = p.sync().json()["data"]
        assert data["status"] == "fulfilled" and data["amount_cents"] == 1520
    p.query.assert_called_once()
    assert "/out-trade-no/" + p.no + "?mchid=1900000001" in p.query.call_args.args[0]
    assert_delivered_once(client, p)


def test_uncertain_or_mismatched_query_never_grants_or_unlocks(client, interrupted):
    p = interrupted
    p.query.side_effect = [
        httpx.ReadTimeout("private details"),
        httpx.Response(200, json={}),
        p.response(mchid="other"),
        p.response(appid="other"),
        p.response(out_trade_no="other"),
        p.response(transaction_id=" "),
        p.response(amount={"total": 1521, "currency": "CNY"}),
        p.response(amount={"total": 1520, "currency": "USD"}),
        p.response(trade_state="NOTPAY", transaction_id=None),
    ]
    for status in [503, 503, 503, 503, 503, 503, 409, 409, 200]:
        result = p.sync()
        assert result.status_code == status and "private details" not in result.text
        if status == 200:
            assert result.json()["data"]["payment_status"] == "processing"
    assert (
        client.post(p.url + "/pay", headers=p.user, json={"provider": "wechat"}).status_code == 409
    )
    assert client.post(p.url + "/cancel", headers=p.user).status_code == 409
    ticket = coupon_status(client, p.user, p.code)
    assert ticket["locked_ref"] == p.no and ticket["locked_until"] is None
    with client.app.state.session_factory() as db:
        assert not db.scalar(select(CommerceLedger.id))
        assert db.scalars(select(CommercePayment)).one().provider_trade_no == p.no


def test_concurrent_queries_settle_once(client, interrupted):
    p = interrupted
    barrier = Barrier(2)

    def query(*args, **kwargs):
        barrier.wait(timeout=10)
        return p.response()

    p.query.side_effect = query
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: p.sync(), range(2)))
    assert all(r.is_success and r.json()["data"]["payment_status"] == "paid" for r in results)
    assert_delivered_once(client, p)


def test_callback_wins_while_query_is_in_flight(client, interrupted, monkeypatch):
    p = interrupted
    event = payment_adapters.WebhookEvent(
        "callback", p.no, "4200000000001", 1520, "CNY", True, {"trade_state": "SUCCESS"}
    )
    monkeypatch.setattr(payment_adapters.WechatPayAdapter, "verify_webhook", lambda *a: event)

    def callback():
        return client.post("/api/v1/commerce/webhooks/wechat", content="{}")

    def query(*args, **kwargs):
        assert callback().is_success
        return p.response(trade_state="NOTPAY", transaction_id=None)

    p.query.side_effect = query
    data = p.sync().json()["data"]
    assert data["status"] == "fulfilled" and data["payments"][0]["status"] == "paid"
    assert callback().is_success
    assert_delivered_once(client, p)


def test_recover_grant_after_payment_commit(client, interrupted, monkeypatch):
    p = interrupted
    with monkeypatch.context() as m:
        m.setattr(commerce, "_fulfill", lambda *args: None)
        assert p.sync().json()["data"]["status"] == "paid"
    assert coupon_status(client, p.user, p.code)["status"] == "locked"
    assert p.sync().json()["data"]["status"] == "fulfilled"
    p.query.assert_called_once()
    assert_delivered_once(client, p)


def test_only_original_pending_online_payment_is_queried(client, interrupted):
    p = interrupted
    with client.app.state.session_factory() as db:
        payment = db.scalars(select(CommercePayment)).one()
        payment.amount_cents += 1
        db.commit()
    assert p.sync().status_code == 409
    p.query.assert_not_called()


def test_sandbox_does_not_query_a_real_channel(client, monkeypatch):
    _, user, _, url = setup(client)
    adapter = Mock()
    monkeypatch.setattr(payment_adapters, "adapter_for", adapter)
    assert client.post(url + "/sync-payment", headers=user).status_code == 409
    assert client.post(url + "/pay", headers=user, json={"provider": "sandbox"}).is_success
    assert client.post(url + "/sync-payment", headers=user).status_code == 409
    adapter.assert_not_called()


def test_alipay_original_order_can_be_queried_with_new_purchases_disabled(client, monkeypatch):
    admin, user, code, url = setup(client)
    no = url.rsplit("/", 1)[1]
    settings = client.app.state.settings
    for key in ("alipay_app_id", "alipay_private_key", "alipay_public_key"):
        monkeypatch.setattr(settings, key, "test")
    monkeypatch.setattr(settings, "commerce_online_enabled", True)
    assert client.put(ADMIN + "config", headers=admin, json={"payment_mode": "alipay"}).is_success
    adapter = Mock()
    adapter.create_page.return_value = payment_adapters.PaymentIntent(
        "alipay", no, "https://example.test/pay", {}
    )
    adapter.query.return_value = payment_adapters.WebhookEvent(
        "alipay:query:test", no, "trade-a", 1520, "CNY", True, {"trade_status": "TRADE_SUCCESS"}
    )
    factory = Mock(return_value=adapter)
    monkeypatch.setattr(payment_adapters, "adapter_for", factory)
    assert client.post(url + "/pay", headers=user, json={"provider": "alipay"}).is_success
    assert client.put(ADMIN + "config", headers=admin, json={"payment_mode": "manual"}).is_success
    assert client.post(url + "/sync-payment", headers=user).json()["data"]["status"] == "fulfilled"
    factory.assert_called_with(settings, "alipay")
    adapter.create_page.assert_called_once()
    adapter.query.assert_called_once_with(no)
    assert coupon_status(client, user, code)["status"] == "used"
