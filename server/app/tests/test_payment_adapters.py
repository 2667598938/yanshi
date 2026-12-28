"""在线支付适配器：微信签名/回调解密与支付宝 RSA2 验签。"""

import base64
import json
import time
from types import SimpleNamespace
from urllib.parse import parse_qsl

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.modules.commerce.services.payment_adapters import (
    AlipayAdapter,
    PaymentError,
    WechatPayAdapter,
)


def pem_pair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public = (
        key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return private, public


def wechat_settings(platform_public):
    private, _ = pem_pair()
    return SimpleNamespace(
        public_origin="http://127.0.0.1:27341",
        wechat_pay_mch_id="1900000001",
        wechat_pay_app_id="wx-test-app",
        wechat_pay_api_v3_key="a" * 32,
        wechat_pay_cert_serial="SERIAL123",
        wechat_pay_private_key=private,
        wechat_pay_platform_public_key=platform_public,
        wechat_pay_notify_url="",
    )


def test_wechat_native_request_and_webhook_decrypt():
    platform_private, platform_public = pem_pair()
    settings = wechat_settings(platform_public)
    adapter = WechatPayAdapter(settings)

    def handler(request):
        assert request.headers["Authorization"].startswith("WECHATPAY2-SHA256-RSA2048 ")
        return signed_response(platform_private, 200, json={"code_url": "weixin://wxpay/test"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    intent = adapter.create_native("YS20261209001", 1990, "研时会员", client=client)
    assert intent.payment_url == "weixin://wxpay/test"

    data = {
        "mchid": settings.wechat_pay_mch_id,
        "appid": settings.wechat_pay_app_id,
        "out_trade_no": "YS20261209001",
        "transaction_id": "4200001234",
        "trade_state": "SUCCESS",
        "amount": {"total": 1990, "currency": "CNY"},
    }
    nonce = b"abcdefghijkl"
    aad = "transaction"
    ciphertext = base64.b64encode(
        AESGCM(settings.wechat_pay_api_v3_key.encode()).encrypt(
            nonce, json.dumps(data).encode(), aad.encode()
        )
    ).decode()
    outer = {
        "id": "evt-1",
        "event_type": "TRANSACTION.SUCCESS",
        "resource": {
            "algorithm": "AEAD_AES_256_GCM",
            "ciphertext": ciphertext,
            "nonce": nonce.decode(),
            "associated_data": aad,
        },
    }
    body = json.dumps(outer, separators=(",", ":"))
    ts = str(int(time.time()))
    sign_nonce = "nonce123"
    message = f"{ts}\n{sign_nonce}\n{body}\n".encode()
    signature = base64.b64encode(
        serialization.load_pem_private_key(platform_private.encode(), None).sign(
            message, padding.PKCS1v15(), hashes.SHA256()
        )
    ).decode()
    headers = {
        "wechatpay-timestamp": ts,
        "wechatpay-nonce": sign_nonce,
        "wechatpay-signature": signature,
    }
    event = adapter.verify_webhook(headers, body)
    assert event.paid is True
    assert event.order_no == "YS20261209001"
    assert event.provider_trade_no == "4200001234"
    assert event.amount_cents == 1990

    with pytest.raises(PaymentError):
        adapter.verify_webhook(headers, body.replace('"id":"evt-1"', '"id":"evt-2"'))
    with pytest.raises(PaymentError):
        adapter.verify_webhook(headers, body, now=time.time() + 400)


def test_alipay_page_signature_and_notify_verification():
    private, public = pem_pair()
    settings = SimpleNamespace(
        public_origin="http://127.0.0.1:27341",
        alipay_app_id="202100-test",
        alipay_private_key=private,
        alipay_public_key=public,
        alipay_notify_url="",
    )
    adapter = AlipayAdapter(settings)
    intent = adapter.create_page("YS20261209002", 4900, "研时季卡")
    assert intent.payment_url.startswith("https://openapi.alipay.com/gateway.do?")
    assert "sign=" in intent.payment_url
    assert "out_trade_no" in intent.payment_url

    params = {
        "app_id": "202100-test",
        "out_trade_no": "YS20261209002",
        "trade_no": "2026120922001",
        "trade_status": "TRADE_SUCCESS",
        "total_amount": "49.00",
        "notify_id": "notify-1",
    }
    params["sign"] = adapter._sign(params)
    params["sign_type"] = "RSA2"
    event = adapter.verify_webhook(params)
    assert event.paid is True
    assert event.order_no == "YS20261209002"
    assert event.amount_cents == 4900

    settings.alipay_seller_id = "expected"
    with pytest.raises(PaymentError, match="卖家"):
        adapter.verify_webhook(params)
    settings.alipay_seller_id = ""
    params["total_amount"] = "0.01"
    with pytest.raises(PaymentError):
        adapter.verify_webhook(params)


def test_real_provider_defaults_closed_and_callback_disabled(client):
    from app.tests.conftest import login

    data = login(client, "admin@test.com", "Admin2028")
    headers = {"Authorization": "Bearer " + data["access_token"]}
    settings = client.app.state.settings
    settings.commerce_online_enabled = False
    config = client.put(
        "/api/v1/admin/commerce/config",
        headers=headers,
        json={"payment_mode": "wechat"},
    )
    assert config.status_code == 200, config.text
    products = client.get("/api/v1/commerce/products").json()["data"]
    assert products["payment_mode"] == "wechat"
    assert products["purchasable"] is False
    callback = client.post(
        "/api/v1/commerce/webhooks/wechat",
        content=b'{"id":"x"}',
        headers={"Content-Type": "application/json"},
    )
    assert callback.status_code == 503
    assert callback.json()["code"] == 50303


def test_wechat_query_normalizes_trade_state(tmp_path):
    platform_private, platform_public = pem_pair()
    settings = wechat_settings(platform_public)
    adapter = WechatPayAdapter(settings)
    payload = {
        "mchid": settings.wechat_pay_mch_id,
        "appid": settings.wechat_pay_app_id,
        "out_trade_no": "YS20261209003",
        "transaction_id": "4200009999",
        "trade_state": "SUCCESS",
        "amount": {"total": 990, "currency": "CNY"},
    }
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: signed_response(platform_private, 200, json=payload)
        )
    )
    event = adapter.query("YS20261209003", client=client)
    assert event.paid is True
    assert event.order_no == "YS20261209003"
    assert event.provider_trade_no == "4200009999"
    assert event.amount_cents == 990


def test_alipay_query_verifies_raw_response_node():
    private, public = pem_pair()
    settings = SimpleNamespace(
        public_origin="http://127.0.0.1:27341",
        alipay_app_id="202100-test",
        alipay_private_key=private,
        alipay_public_key=public,
        alipay_notify_url="",
    )
    adapter = AlipayAdapter(settings)
    node = {
        "code": "10000",
        "msg": "Success",
        "out_trade_no": "YS20261209004",
        "trade_no": "2026120922002",
        "trade_status": "TRADE_SUCCESS",
        "total_amount": "29.00",
    }
    raw_node = json.dumps(node, separators=(",", ":"), ensure_ascii=False)
    signature = base64.b64encode(
        serialization.load_pem_private_key(private.encode(), None).sign(
            raw_node.encode(), padding.PKCS1v15(), hashes.SHA256()
        )
    ).decode()
    body = '{"alipay_trade_query_response":' + raw_node + ',"sign":"' + signature + '"}'
    client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, text=body)))
    event = adapter.query("YS20261209004", client=client)
    assert event.paid is True
    assert event.order_no == "YS20261209004"
    assert event.provider_trade_no == "2026120922002"
    assert event.amount_cents == 2900


def test_wechat_refund_create_and_query_status():
    platform_private, platform_public = pem_pair()
    settings = wechat_settings(platform_public)
    adapter = WechatPayAdapter(settings)
    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        assert request.headers["Authorization"].startswith("WECHATPAY2-SHA256-RSA2048 ")
        return signed_response(
            platform_private,
            200,
            json={
                "refund_id": "5030000001",
                "out_refund_no": "RF20261209001",
                "status": "PROCESSING",
                "amount": {"refund": 1200, "total": 1900, "currency": "CNY"},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = adapter.create_refund(
        "YS20261209001", "RF20261209001", 1200, 1900, "部分退款", client=client
    )
    assert seen["path"] == "/v3/refund/domestic/refunds"
    assert seen["body"]["out_refund_no"] == "RF20261209001"
    assert seen["body"]["amount"] == {"refund": 1200, "total": 1900, "currency": "CNY"}
    assert result.status == "processing"
    assert result.provider_refund_no == "5030000001"

    def query_handler(request):
        assert request.url.path == "/v3/refund/domestic/refunds/RF20261209001"
        return signed_response(
            platform_private,
            200,
            json={
                "refund_id": "5030000001",
                "out_refund_no": "RF20261209001",
                "status": "SUCCESS",
                "amount": {"refund": 1200, "total": 1900, "currency": "CNY"},
            },
        )

    queried = adapter.query_refund(
        "RF20261209001", client=httpx.Client(transport=httpx.MockTransport(query_handler))
    )
    assert queried.status == "success"
    assert queried.provider_refund_no == "5030000001"


def test_alipay_refund_create_and_query_verify_signature():
    private, public = pem_pair()
    settings = SimpleNamespace(
        public_origin="http://127.0.0.1:27341",
        alipay_app_id="202100-test",
        alipay_private_key=private,
        alipay_public_key=public,
        alipay_notify_url="",
    )
    adapter = AlipayAdapter(settings)
    node = {
        "code": "10000",
        "msg": "Success",
        "trade_no": "2026120922003",
        "out_trade_no": "YS20261209005",
        "refund_fee": "12.00",
    }
    raw_node = json.dumps(node, separators=(",", ":"), ensure_ascii=False)
    signature = base64.b64encode(
        serialization.load_pem_private_key(private.encode(), None).sign(
            raw_node.encode(), padding.PKCS1v15(), hashes.SHA256()
        )
    ).decode()
    body = '{"alipay_trade_refund_response":' + raw_node + ',"sign":"' + signature + '"}'
    seen = {}

    def handler(request):
        seen["method"] = dict(parse_qsl(request.content.decode()))["method"]
        return httpx.Response(200, text=body)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = adapter.create_refund("YS20261209005", "RF20261209005", 1200, 4900, "退款", client)
    assert seen["method"] == "alipay.trade.refund"
    assert result.status == "success"
    assert result.amount_cents == 1200
    assert result.provider_refund_no == "2026120922003"

    query_node = {
        "code": "10000",
        "msg": "Success",
        "refund_status": "REFUND_SUCCESS",
        "refund_amount": "12.00",
        "trade_no": "2026120922003",
    }
    raw_query = json.dumps(query_node, separators=(",", ":"), ensure_ascii=False)
    query_signature = base64.b64encode(
        serialization.load_pem_private_key(private.encode(), None).sign(
            raw_query.encode(), padding.PKCS1v15(), hashes.SHA256()
        )
    ).decode()
    query_body = (
        '{"alipay_trade_fastpay_refund_query_response":'
        + raw_query
        + ',"sign":"'
        + query_signature
        + '"}'
    )
    query_client = httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, text=query_body))
    )
    queried = adapter.query_refund("RF20261209005", client=query_client)
    assert queried.status == "success"
    assert queried.amount_cents == 1200


@pytest.mark.parametrize("amount", [None, 0, "1.5", True])
def test_wechat_refund_does_not_substitute_requested_amount(amount):
    platform_private, public = pem_pair()
    adapter = WechatPayAdapter(wechat_settings(public))
    response = {
        "refund_id": "provider-id",
        "status": "SUCCESS",
        "out_refund_no": "R1",
        "amount": {},
    }
    if amount is not None:
        response["amount"]["refund"] = amount
    transport = httpx.MockTransport(
        lambda request: signed_response(platform_private, 200, json=response)
    )
    with httpx.Client(transport=transport) as client, pytest.raises(PaymentError):
        adapter.create_refund("order", "R1", 1900, 1900, client=client)


@pytest.mark.parametrize("amount", [None, "0.00", "NaN", "1.005", "-1.00", True])
def test_alipay_requires_positive_exact_refund_cents(amount):
    node = {"trade_no": "trade-1", "refund_fee": amount}
    with pytest.raises(PaymentError):
        AlipayAdapter._refund_result(node, "r1", "success", "refund_fee")


@pytest.mark.parametrize("amount", ["49.004", "49.005", "0", "-1", "1e2"])
def test_success_notification_requires_exact_cents(amount):
    private, public = pem_pair()
    adapter = AlipayAdapter(
        SimpleNamespace(alipay_app_id="test", alipay_private_key=private, alipay_public_key=public)
    )
    params = {
        "app_id": "test",
        "trade_no": "trade",
        "out_trade_no": "order",
        "trade_status": "TRADE_SUCCESS",
        "total_amount": amount,
    }
    params["sign"] = adapter._sign(params)
    with pytest.raises(PaymentError, match="金额"):
        adapter.verify_webhook(params)


@pytest.mark.parametrize(
    "change",
    [
        {"amount": {"total": 1990.8, "currency": "CNY"}},
        {"amount": {"total": True, "currency": "CNY"}},
        {"amount": {"total": 1990}},
        {"amount": {}},
        {"transaction_id": ""},
        {"out_trade_no": "other"},
        {"appid": "other"},
    ],
)
def test_wechat_query_requires_matching_payment_evidence(change):
    platform_private, public = pem_pair()
    settings = wechat_settings(public)
    adapter = WechatPayAdapter(settings)
    data = {
        "mchid": settings.wechat_pay_mch_id,
        "appid": settings.wechat_pay_app_id,
        "out_trade_no": "order",
        "transaction_id": "trade",
        "trade_state": "SUCCESS",
        "amount": {"total": 1990, "currency": "CNY"},
    } | change
    transport = httpx.MockTransport(lambda req: signed_response(platform_private, 200, json=data))
    with httpx.Client(transport=transport) as client, pytest.raises(PaymentError):
        adapter.query("order", client=client)


def signed_response(private, status, **kwargs):
    response = httpx.Response(status, **kwargs)
    ts = str(int(time.time()))
    message = f"{ts}\nnonce\n{response.text}\n".encode()
    signature = serialization.load_pem_private_key(private.encode(), None).sign(
        message, padding.PKCS1v15(), hashes.SHA256()
    )
    response.headers.update(
        {
            "wechatpay-timestamp": ts,
            "wechatpay-nonce": "nonce",
            "wechatpay-signature": base64.b64encode(signature).decode(),
        }
    )
    return response


def test_unsigned_query_rejected():
    _, public = pem_pair()
    adapter = WechatPayAdapter(wechat_settings(public))
    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda req: httpx.Response(200, json={}))
        ) as client,
        pytest.raises(PaymentError, match="验签头"),
    ):
        adapter.query("YS1", client=client)


def test_signed_refund_query_rejects_duplicate_fields_and_foreign_signature():
    private, public = pem_pair()
    other, _ = pem_pair()
    adapter = WechatPayAdapter(wechat_settings(public))
    body = '{"out_refund_no":"R1","status":"FAILED","status":"SUCCESS"}'
    for key, reason in [(private, "重复字段"), (other, "验签失败")]:
        response = signed_response(key, 200, content=body.encode())
        transport = httpx.MockTransport(lambda req, reply=response: reply)
        with httpx.Client(transport=transport) as client, pytest.raises(PaymentError, match=reason):
            adapter.query_refund("R1", client=client)
