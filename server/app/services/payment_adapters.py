"""在线支付适配器：微信支付 API v3 与支付宝 RSA2。

真实扣费仍由 `COMMERCE_ONLINE_ENABLED` 总开关关闭；本模块只提供可验证的
请求签名、回调验签解密和查单能力，未配置凭证时不会发起网络请求。
"""

import base64
import json
import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class PaymentError(Exception):
    """支付渠道不可用、签名失败或回包异常；对外统一转成 503/400。"""


@dataclass
class PaymentIntent:
    provider: str
    trade_no: str
    payment_url: str
    raw: dict


@dataclass
class RefundResult:
    provider: str
    refund_no: str
    provider_refund_no: str
    status: str
    amount_cents: int
    raw: dict


@dataclass
class WebhookEvent:
    event_id: str
    order_no: str
    provider_trade_no: str
    amount_cents: int
    currency: str
    paid: bool
    payload: dict


@dataclass
class RefundNotice:
    event_id: str
    order_no: str
    provider_trade_no: str
    total_cents: int
    refund_no: str
    provider_refund_no: str
    amount_cents: int | None
    status: str


def _identifier(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 80:
        raise PaymentError("渠道单号无效")
    return value


def _cents(value):
    if type(value) is not int or value <= 0:
        raise PaymentError("渠道金额无效")
    return value


def _validate_refund(amount_cents, total_cents):
    if _cents(amount_cents) > _cents(total_cents):
        raise PaymentError("退款金额超过原订单金额")


def _transport(client):
    # A supplied offline transport may be falsey. Never switch it to live HTTP.
    return httpx if client is None else client


def _yuan(value):
    if not re.fullmatch(r"[0-9]{1,14}(?:[.][0-9]{1,2})?", str(value)):
        raise PaymentError("支付宝金额无效")
    return _cents(int(Decimal(str(value)) * 100))


def _unique(items):
    data = dict(items)
    if len(data) != len(items):
        raise PaymentError("渠道回包存在重复字段")
    return data


def _pem_value(value):
    """兼容把 PEM 塞进单行环境变量时使用的字面量 \n。"""
    return value.replace("\\n", "\n") if "\\n" in value else value


def _pem_private(value):
    try:
        return serialization.load_pem_private_key(_pem_value(value).encode(), password=None)
    except Exception as exc:
        raise PaymentError("商户私钥格式无效") from exc


def _pem_public(value):
    try:
        return serialization.load_pem_public_key(value.encode())
    except Exception:
        # 支付宝后台常给不带 PEM 头的 base64 公钥
        try:
            body = "\n".join(_pem_value(value).strip().splitlines())
            wrapped = (
                "-----BEGIN PUBLIC KEY-----\n"
                + "\n".join(body[i : i + 64] for i in range(0, len(body), 64))
                + "\n-----END PUBLIC KEY-----\n"
            )
            return serialization.load_pem_public_key(wrapped.encode())
        except Exception as exc:
            raise PaymentError("平台公钥格式无效") from exc


def _b64(value):
    return base64.b64encode(value).decode()


class WechatPayAdapter:
    provider = "wechat"
    api_base = "https://api.mch.weixin.qq.com"

    def __init__(self, settings):
        self.settings = settings

    def configured(self):
        return bool(
            self.settings.wechat_pay_mch_id
            and self.settings.wechat_pay_app_id
            and self.settings.wechat_pay_api_v3_key
            and self.settings.wechat_pay_cert_serial
            and self.settings.wechat_pay_private_key
            and self.settings.wechat_pay_platform_public_key
            and len(self.settings.wechat_pay_api_v3_key) == 32
        )

    def _auth_header(self, method, path, body, timestamp=None, nonce=None):
        ts = str(timestamp or int(time.time()))
        nonce = nonce or secrets.token_hex(16)
        message = f"{method}\n{path}\n{ts}\n{nonce}\n{body}\n".encode()
        signature = _pem_private(self.settings.wechat_pay_private_key).sign(
            message, padding.PKCS1v15(), hashes.SHA256()
        )
        return (
            "WECHATPAY2-SHA256-RSA2048 "
            f'mchid="{self.settings.wechat_pay_mch_id}",'
            f'nonce_str="{nonce}",'
            f'signature="{_b64(signature)}",'
            f'timestamp="{ts}",'
            f'serial_no="{self.settings.wechat_pay_cert_serial}"'
        )

    def create_native(self, order_no, amount_cents, description, client=None):
        if not self.configured():
            raise PaymentError("微信支付商户凭证未配置")
        _cents(amount_cents)
        path = "/v3/pay/transactions/native"
        notify_url = getattr(self.settings, "wechat_pay_notify_url", "") or (
            self.settings.public_origin.rstrip("/") + "/api/v1/commerce/webhooks/wechat"
        )
        body = json.dumps(
            {
                "appid": self.settings.wechat_pay_app_id,
                "mchid": self.settings.wechat_pay_mch_id,
                "description": (description or "研时会员")[:127],
                "out_trade_no": order_no,
                "notify_url": notify_url,
                "amount": {"total": amount_cents, "currency": "CNY"},
            },
            separators=(",", ":"),
            ensure_ascii=False,
        )
        headers = {
            "Authorization": self._auth_header("POST", path, body),
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        try:
            response = _transport(client).post(
                self.api_base + path, content=body, headers=headers, timeout=10
            )
            if response.status_code >= 400:
                raise PaymentError(f"微信支付下单失败：HTTP {response.status_code}")
            data = self._signed_json(response)
            code_url = data.get("code_url", "")
            if not code_url:
                raise PaymentError("微信支付下单未返回二维码链接")
            return PaymentIntent("wechat", order_no, code_url, {"code_url": code_url})
        except PaymentError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise PaymentError("微信支付网络请求失败") from exc

    def _verify_signature(self, headers, raw_body, now=None):
        if not self.configured():
            raise PaymentError("微信支付商户凭证未配置")
        platform_key = getattr(self.settings, "wechat_pay_platform_public_key", "")
        if not platform_key:
            raise PaymentError("微信支付平台公钥未配置，无法验签")
        ts = str(headers.get("wechatpay-timestamp") or headers.get("Wechatpay-Timestamp") or "")
        nonce = str(headers.get("wechatpay-nonce") or headers.get("Wechatpay-Nonce") or "")
        signature = str(
            headers.get("wechatpay-signature") or headers.get("Wechatpay-Signature") or ""
        )
        if not ts or not nonce or not signature:
            raise PaymentError("微信支付回调缺少验签头")
        current = int(now or time.time())
        try:
            if abs(current - int(ts)) > 300:
                raise PaymentError("微信支付回调时间戳超出窗口")
        except ValueError as exc:
            raise PaymentError("微信支付回调时间戳无效") from exc
        message = f"{ts}\n{nonce}\n{raw_body}\n".encode()
        try:
            _pem_public(platform_key).verify(
                base64.b64decode(signature), message, padding.PKCS1v15(), hashes.SHA256()
            )
        except PaymentError:
            raise
        except Exception as exc:
            raise PaymentError("微信支付回调验签失败") from exc

    def _signed_json(self, response):
        text = response.content.decode("utf-8")
        self._verify_signature(response.headers, text)
        data = json.loads(text, object_pairs_hook=_unique)
        if not isinstance(data, dict):
            raise PaymentError("微信回包不是对象")
        return data

    def verify_webhook(self, headers, raw_body, now=None):
        self._verify_signature(headers, raw_body, now)
        try:
            outer = json.loads(raw_body, object_pairs_hook=_unique)
            resource = outer["resource"]
            key = self.settings.wechat_pay_api_v3_key.encode()
            ciphertext = base64.b64decode(resource["ciphertext"])
            plain = AESGCM(key).decrypt(
                str(resource["nonce"]).encode(),
                ciphertext,
                str(resource.get("associated_data", "")).encode(),
            )
            data = json.loads(plain, object_pairs_hook=_unique)
        except Exception as exc:
            raise PaymentError("微信支付回调解密失败") from exc
        if not isinstance(data, dict) or data.get("mchid") != self.settings.wechat_pay_mch_id:
            raise PaymentError("微信支付回调商户号不一致")
        amount = data.get("amount")
        if not isinstance(amount, dict) or amount.get("currency", "CNY") != "CNY":
            raise PaymentError("微信支付回调金额或币种无效")
        if "refund_status" in data or str(outer.get("event_type")).startswith("REFUND."):
            status = data.get("refund_status")
            if (
                status not in ("SUCCESS", "CLOSED", "ABNORMAL")
                or outer.get("event_type") != "REFUND." + status
                or data.get("appid", self.settings.wechat_pay_app_id)
                != self.settings.wechat_pay_app_id
            ):
                raise PaymentError("微信退款通知状态或应用不一致")
            return RefundNotice(
                _identifier(outer.get("id")),
                _identifier(data.get("out_trade_no")),
                _identifier(data.get("transaction_id")),
                _cents(amount.get("total")),
                _identifier(data.get("out_refund_no")),
                _identifier(data.get("refund_id")),
                _cents(amount.get("refund")),
                self._refund_status(status),
            )
        if outer.get("event_type") != "TRANSACTION.SUCCESS" or amount.get("currency") != "CNY":
            raise PaymentError("微信支付回调类型或币种无效")
        if data.get("appid") != self.settings.wechat_pay_app_id:
            raise PaymentError("微信支付回调应用号不一致")
        if data.get("trade_state") == "SUCCESS" and not data.get("transaction_id"):
            raise PaymentError("微信支付成功回调缺少支付单号")
        amount = data.get("amount") or {}
        paid = data.get("trade_state") == "SUCCESS"
        return WebhookEvent(
            event_id=outer.get("id") or f"wechat:{data.get('transaction_id', '')}",
            order_no=_identifier(data.get("out_trade_no")),
            provider_trade_no=_identifier(data.get("transaction_id")) if paid else "",
            amount_cents=_cents(amount.get("total")),
            currency=str(amount.get("currency") or "CNY"),
            paid=paid,
            payload={
                "event_type": outer.get("event_type", ""),
                "trade_state": data.get("trade_state"),
            },
        )

    @staticmethod
    def _refund_status(value):
        return {
            "SUCCESS": "success",
            "PROCESSING": "processing",
            "ABNORMAL": "processing",
            "CLOSED": "failed",
        }.get(str(value or "").upper(), "processing")

    def create_refund(self, order_no, refund_no, amount_cents, total_cents, reason="", client=None):
        if not self.configured():
            raise PaymentError("微信支付商户凭证未配置")
        _validate_refund(amount_cents, total_cents)
        path = "/v3/refund/domestic/refunds"
        body = json.dumps(
            {
                "out_trade_no": order_no,
                "out_refund_no": refund_no,
                "notify_url": getattr(self.settings, "wechat_pay_notify_url", "")
                or self.settings.public_origin.rstrip("/") + "/api/v1/commerce/webhooks/wechat",
                "reason": (reason or "研时退款")[:80],
                "amount": {
                    "refund": amount_cents,
                    "total": total_cents,
                    "currency": "CNY",
                },
            },
            separators=(",", ":"),
            ensure_ascii=False,
        )
        headers = {
            "Authorization": self._auth_header("POST", path, body),
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        try:
            response = _transport(client).post(
                self.api_base + path, content=body, headers=headers, timeout=10
            )
            if response.status_code >= 400:
                raise PaymentError(f"微信退款申请失败：HTTP {response.status_code}")
            data = self._signed_json(response)
        except PaymentError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise PaymentError("微信退款申请网络请求失败") from exc
        if (
            not isinstance(data, dict)
            or data.get("out_refund_no") != refund_no
            or not isinstance(data.get("amount"), dict)
            or data["amount"].get("currency") != "CNY"
        ):
            raise PaymentError("微信退款单号或币种不一致")
        provider_refund_no = _identifier(data.get("refund_id"))
        if not provider_refund_no:
            raise PaymentError("微信退款申请未返回退款单号")
        return RefundResult(
            "wechat",
            refund_no,
            provider_refund_no,
            self._refund_status(data.get("status")),
            _cents((data.get("amount") or {}).get("refund")),
            data,
        )

    def query_refund(self, refund_no, client=None):
        if not self.configured():
            raise PaymentError("微信支付商户凭证未配置")
        path = f"/v3/refund/domestic/refunds/{refund_no}"
        try:
            response = _transport(client).get(
                self.api_base + path,
                headers={"Authorization": self._auth_header("GET", path, "")},
                timeout=10,
            )
            if response.status_code >= 400:
                raise PaymentError(f"微信退款查询失败：HTTP {response.status_code}")
            data = self._signed_json(response)
        except PaymentError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise PaymentError("微信退款查询网络请求失败") from exc
        if (
            not isinstance(data, dict)
            or data.get("out_refund_no") != refund_no
            or not isinstance(data.get("amount"), dict)
            or data["amount"].get("currency") != "CNY"
        ):
            raise PaymentError("微信退款单号或币种不一致")
        provider_refund_no = _identifier(data.get("refund_id"))
        if not provider_refund_no:
            raise PaymentError("微信退款查询未返回退款单号")
        return RefundResult(
            "wechat",
            refund_no,
            provider_refund_no,
            self._refund_status(data.get("status")),
            _cents((data.get("amount") or {}).get("refund")),
            data,
        )

    def query(self, order_no, client=None):
        if not self.configured():
            raise PaymentError("微信支付商户凭证未配置")
        path = (
            f"/v3/pay/transactions/out-trade-no/{order_no}?mchid={self.settings.wechat_pay_mch_id}"
        )
        try:
            response = _transport(client).get(
                self.api_base + path,
                headers={"Authorization": self._auth_header("GET", path, "")},
                timeout=10,
            )
            if response.status_code >= 400:
                raise PaymentError(f"微信查单失败：HTTP {response.status_code}")
            data = self._signed_json(response)
        except PaymentError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise PaymentError("微信查单网络请求失败") from exc
        if (
            data.get("mchid") != self.settings.wechat_pay_mch_id
            or data.get("appid") != self.settings.wechat_pay_app_id
            or data.get("out_trade_no") != order_no
            or not isinstance(data.get("amount"), dict)
            or not data["amount"].get("currency")
        ):
            raise PaymentError("微信查单商户号不一致")
        amount = data.get("amount") or {}
        paid = data.get("trade_state") == "SUCCESS"
        trade_no = (
            _identifier(data.get("transaction_id"))
            if paid or data.get("transaction_id")
            else order_no
        )
        return WebhookEvent(
            event_id="wechat:query:" + trade_no,
            order_no=order_no,
            provider_trade_no=trade_no,
            amount_cents=_cents(amount.get("total")),
            currency=str(amount.get("currency") or "CNY"),
            paid=paid,
            payload={"source": "query", "trade_state": data.get("trade_state")},
        )


class AlipayAdapter:
    provider = "alipay"
    gateway = "https://openapi.alipay.com/gateway.do"

    def __init__(self, settings):
        self.settings = settings

    def configured(self):
        return bool(
            self.settings.alipay_app_id
            and self.settings.alipay_private_key
            and self.settings.alipay_public_key
        )

    def _sign(self, params):
        content = "&".join(
            f"{key}={value}"
            for key, value in sorted(params.items())
            if key != "sign" and value not in (None, "")
        )
        signature = _pem_private(self.settings.alipay_private_key).sign(
            content.encode(), padding.PKCS1v15(), hashes.SHA256()
        )
        return _b64(signature)

    def create_page(self, order_no, amount_cents, subject):
        if not self.configured():
            raise PaymentError("支付宝商户凭证未配置")
        _cents(amount_cents)
        amount = f"{Decimal(amount_cents) / 100:.2f}"
        notify_url = getattr(self.settings, "alipay_notify_url", "") or (
            self.settings.public_origin.rstrip("/") + "/api/v1/commerce/webhooks/alipay"
        )
        params = {
            "app_id": self.settings.alipay_app_id,
            "method": "alipay.trade.page.pay",
            "format": "JSON",
            "charset": "utf-8",
            "sign_type": "RSA2",
            "timestamp": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
            "version": "1.0",
            "notify_url": notify_url,
            "biz_content": json.dumps(
                {
                    "out_trade_no": order_no,
                    "product_code": "FAST_INSTANT_TRADE_PAY",
                    "total_amount": amount,
                    "subject": (subject or "研时会员")[:256],
                },
                separators=(",", ":"),
                ensure_ascii=False,
            ),
        }
        params["sign"] = self._sign(params)
        return PaymentIntent(
            "alipay", order_no, self.gateway + "?" + urlencode(params), {"out_trade_no": order_no}
        )

    def verify_webhook(self, params):
        if not self.configured():
            raise PaymentError("支付宝商户凭证未配置")
        signature = str(params.get("sign") or "")
        if not signature:
            raise PaymentError("支付宝回调缺少签名")
        copy = {k: v for k, v in params.items() if k not in {"sign", "sign_type"}}
        content = "&".join(
            f"{key}={value}" for key, value in sorted(copy.items()) if value not in (None, "")
        )
        try:
            _pem_public(self.settings.alipay_public_key).verify(
                base64.b64decode(signature),
                content.encode(),
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        except PaymentError:
            raise
        except Exception as exc:
            raise PaymentError("支付宝回调验签失败") from exc
        if str(params.get("app_id") or "") != self.settings.alipay_app_id:
            raise PaymentError("支付宝回调应用号不一致")
        seller_id = getattr(self.settings, "alipay_seller_id", "")
        if seller_id and params.get("seller_id") != seller_id:
            raise PaymentError("支付宝回调商户号不一致")
        amount_cents = _yuan(params.get("total_amount"))
        if (
            params.get("gmt_refund")
            or params.get("out_biz_no")
            or any(
                params.get(key) and not re.fullmatch(r"0+(?:[.]0{1,2})?", str(params[key]))
                for key in ("refund_fee", "refund_amount")
            )
        ):
            # refund_fee 可能是累计值，只用通知触发一次签名查单。
            return RefundNotice(
                _identifier(params.get("notify_id")),
                _identifier(params.get("out_trade_no")),
                _identifier(params.get("trade_no")),
                amount_cents,
                _identifier(params.get("out_biz_no")),
                params["trade_no"],
                None,
                "query",
            )
        if not params.get("out_trade_no") or not params.get("trade_no"):
            raise PaymentError("支付宝回调缺少订单号")
        paid = params.get("trade_status") in {"TRADE_SUCCESS", "TRADE_FINISHED"}
        return WebhookEvent(
            event_id=params.get("notify_id") or f"alipay:{params.get('trade_no')}",
            order_no=_identifier(params["out_trade_no"]),
            provider_trade_no=_identifier(params["trade_no"]),
            amount_cents=amount_cents,
            currency="CNY",
            paid=paid,
            payload={"trade_status": params.get("trade_status", "")},
        )

    def _refund_response(self, text, node_key):
        try:
            data = json.loads(text, object_pairs_hook=_unique)
            node, raw_node = _json_node(text, node_key)
        except (ValueError, PaymentError) as exc:
            raise PaymentError("支付宝退款回包无法解析") from exc
        if not isinstance(data, dict) or not isinstance(node, dict) or data.get(node_key) != node:
            raise PaymentError("支付宝响应节点不一致")
        signature = str(data.get("sign") or "")
        if not signature:
            raise PaymentError("支付宝退款回包缺少签名")
        try:
            _pem_public(self.settings.alipay_public_key).verify(
                base64.b64decode(signature),
                raw_node.encode(),
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        except PaymentError:
            raise
        except Exception as exc:
            raise PaymentError("支付宝退款回包验签失败") from exc
        return node

    def create_refund(self, order_no, refund_no, amount_cents, total_cents, reason="", client=None):
        if not self.configured():
            raise PaymentError("支付宝商户凭证未配置")
        _validate_refund(amount_cents, total_cents)
        params = {
            "app_id": self.settings.alipay_app_id,
            "method": "alipay.trade.refund",
            "format": "JSON",
            "charset": "utf-8",
            "sign_type": "RSA2",
            "timestamp": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
            "version": "1.0",
            "biz_content": json.dumps(
                {
                    "out_trade_no": order_no,
                    "refund_amount": f"{Decimal(amount_cents) / 100:.2f}",
                    "out_request_no": refund_no,
                    "refund_reason": (reason or "研时退款")[:256],
                },
                separators=(",", ":"),
                ensure_ascii=False,
            ),
        }
        params["sign"] = self._sign(params)
        try:
            response = _transport(client).post(self.gateway, data=params, timeout=10)
            if response.status_code >= 400:
                raise PaymentError(f"支付宝退款申请失败：HTTP {response.status_code}")
            text = response.text
        except PaymentError:
            raise
        except httpx.HTTPError as exc:
            raise PaymentError("支付宝退款申请网络请求失败") from exc
        node = self._refund_response(text, "alipay_trade_refund_response")
        if str(node.get("code") or "") != "10000":
            raise PaymentError(str(node.get("sub_msg") or node.get("msg") or "支付宝退款失败"))
        if node.get("out_trade_no") != order_no:
            raise PaymentError("支付宝退款订单不一致")
        return RefundResult(
            "alipay",
            refund_no,
            _identifier(node.get("trade_no")),
            "success",
            _yuan(node.get("refund_fee")),
            node,
        )

    def query_refund(self, refund_no, client=None, *, order_no):
        if not self.configured():
            raise PaymentError("支付宝商户凭证未配置")
        params = {
            "app_id": self.settings.alipay_app_id,
            "method": "alipay.trade.fastpay.refund.query",
            "format": "JSON",
            "charset": "utf-8",
            "sign_type": "RSA2",
            "timestamp": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
            "version": "1.0",
            "biz_content": json.dumps(
                {"out_request_no": refund_no, "out_trade_no": order_no},
                separators=(",", ":"),
                ensure_ascii=False,
            ),
        }
        params["sign"] = self._sign(params)
        try:
            response = _transport(client).post(self.gateway, data=params, timeout=10)
            if response.status_code >= 400:
                raise PaymentError(f"支付宝退款查询失败：HTTP {response.status_code}")
            text = response.text
        except PaymentError:
            raise
        except httpx.HTTPError as exc:
            raise PaymentError("支付宝退款查询网络请求失败") from exc
        node = self._refund_response(text, "alipay_trade_fastpay_refund_query_response")
        if str(node.get("code") or "") != "10000":
            raise PaymentError(str(node.get("sub_msg") or node.get("msg") or "支付宝退款查询失败"))
        if node.get("out_trade_no") != order_no or node.get("out_request_no") != refund_no:
            raise PaymentError("支付宝退款查询单号不一致")
        status = "success" if node.get("refund_status") == "REFUND_SUCCESS" else "processing"
        return RefundResult(
            "alipay",
            refund_no,
            _identifier(node.get("trade_no")),
            status,
            _yuan(node.get("refund_amount")),
            node,
        )

    def query(self, order_no, client=None):
        if not self.configured():
            raise PaymentError("支付宝商户凭证未配置")
        params = {
            "app_id": self.settings.alipay_app_id,
            "method": "alipay.trade.query",
            "format": "JSON",
            "charset": "utf-8",
            "sign_type": "RSA2",
            "timestamp": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
            "version": "1.0",
            "biz_content": json.dumps({"out_trade_no": order_no}, separators=(",", ":")),
        }
        params["sign"] = self._sign(params)
        try:
            response = _transport(client).post(self.gateway, data=params, timeout=10)
            if response.status_code >= 400:
                raise PaymentError(f"支付宝查单失败：HTTP {response.status_code}")
            text = response.text
        except PaymentError:
            raise
        except httpx.HTTPError as exc:
            raise PaymentError("支付宝查单网络请求失败") from exc
        try:
            data = json.loads(text, object_pairs_hook=_unique)
            node, raw_node = _json_node(text, "alipay_trade_query_response")
        except (ValueError, PaymentError) as exc:
            raise PaymentError("支付宝查单回包无法解析") from exc
        signature = str(data.get("sign") or "")
        if not signature:
            raise PaymentError("支付宝查单回包缺少签名")
        try:
            _pem_public(self.settings.alipay_public_key).verify(
                base64.b64decode(signature),
                raw_node.encode(),
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        except PaymentError:
            raise
        except Exception as exc:
            raise PaymentError("支付宝查单回包验签失败") from exc
        if (
            not isinstance(node, dict)
            or data.get("alipay_trade_query_response") != node
            or node.get("out_trade_no") != order_no
            or node.get("code") != "10000"
        ):
            raise PaymentError("支付宝查单订单不一致")
        amount_cents = _yuan(node.get("total_amount"))
        status = str(node.get("trade_status") or "")
        return WebhookEvent(
            event_id="alipay:query:" + str(node.get("trade_no") or order_no),
            order_no=str(node.get("out_trade_no") or order_no),
            provider_trade_no=_identifier(node.get("trade_no")),
            amount_cents=amount_cents,
            currency="CNY",
            paid=node.get("code") == "10000" and status in {"TRADE_SUCCESS", "TRADE_FINISHED"},
            payload={"source": "query", "code": node.get("code"), "trade_status": status},
        )


def _json_node(text, key):
    """取出响应节点的原始 JSON 文本；支付宝验签必须针对原文而不是重排后的 dict。"""
    marker = json.dumps(key)
    pos = text.find(marker)
    if pos < 0:
        raise PaymentError(f"回包缺少 {key}")
    colon = text.find(":", pos + len(marker))
    if colon < 0:
        raise PaymentError(f"回包节点 {key} 格式无效")
    start = colon + 1
    while start < len(text) and text[start] in " \t\r\n":
        start += 1
    try:
        node, length = json.JSONDecoder().raw_decode(text[start:])
    except ValueError as exc:
        raise PaymentError(f"回包节点 {key} 无法解析") from exc
    return node, text[start : start + length]


def adapter_for(settings, provider):
    if provider == "wechat":
        return WechatPayAdapter(settings)
    if provider == "alipay":
        return AlipayAdapter(settings)
    raise PaymentError("未知在线支付渠道")
