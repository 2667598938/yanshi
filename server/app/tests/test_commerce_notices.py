import base64
import json
import time
from datetime import timedelta
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.errors import ApiError
from app.models import CommerceLedger, CommerceOrder, CommercePayment, CommerceRefund
from app.services import commerce
from app.services import payment_adapters as pa
from app.tests.test_commerce import _make_paid_sandbox_membership, h, login, member
from app.tests.test_payment_adapters import pem_pair, wechat_settings


@pytest.fixture
def paid(client):
    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    client.put("/api/v1/admin/commerce/config", headers=ah, json={"payment_mode": "sandbox"})
    mh = h(member(client, ah)["access_token"])
    no = _make_paid_sandbox_membership(client, ah, mh, "notice-order-001")["order_no"]
    with client.app.state.session_factory() as db:
        order = db.query(CommerceOrder).filter_by(order_no=no).one()
        payment = db.query(CommercePayment).filter_by(order_id=order.id, status="paid").one()
        yield db, order, payment


def test_replay_identity(paid):
    db, order, payment = paid
    for changes in (dict(amount_cents=1), dict(provider_trade_no="other"), dict(order_no="other")):
        params = dict(
            provider="sandbox",
            order_no=order.order_no,
            provider_trade_no=payment.provider_trade_no,
            event_id="sandbox:" + order.order_no,
            amount_cents=order.amount_cents,
            currency="CNY",
            payload={},
        )
        params.update(changes)
        with pytest.raises(ApiError):
            commerce.mark_paid(db, None, **params)


def setup_refund(paid, provider="wechat"):
    db, order, payment = paid
    payment.provider = provider
    payment.provider_trade_no = "trade"
    refund = CommerceRefund(
        refund_no="RF1",
        order_id=order.id,
        user_id=order.user_id,
        amount_cents=order.amount_cents,
        status="processing",
        reason="fixture",
        reviewer_id=order.user_id,
        provider_refund_no="ref1" if provider == "wechat" else "trade",
    )
    db.add(refund)
    db.commit()
    return refund


@pytest.mark.parametrize(
    "changes",
    [
        dict(amount_cents=0),
        dict(refund_no="other"),
        dict(provider="alipay"),
        dict(provider_refund_no="unrelated"),
    ],
)
def test_unrelated_refund(paid, monkeypatch, changes):
    db, order, _ = paid
    row = setup_refund(paid)
    result = pa.RefundResult("wechat", "RF1", "ref1", "success", order.amount_cents, {})
    vars(result).update(changes)
    monkeypatch.setattr(
        pa, "adapter_for", lambda *a: SimpleNamespace(query_refund=lambda *a, **kw: result)
    )
    with pytest.raises(ApiError):
        commerce.sync_refund(db, None, None, row.refund_no)
    assert order.refunded_cents == 0 and row.status == "processing"


def signed_notice(key, settings, data, event_id="event1"):
    nonce = b"abcdefghijkl"
    encrypted = AESGCM(settings.wechat_pay_api_v3_key.encode()).encrypt(
        nonce, json.dumps(data).encode(), b"refund"
    )
    raw = json.dumps(
        dict(
            id=event_id,
            event_type="REFUND." + data["refund_status"],
            resource=dict(
                algorithm="AEAD_AES_256_GCM",
                nonce=nonce.decode(),
                associated_data="refund",
                ciphertext=base64.b64encode(encrypted).decode(),
            ),
        )
    )
    ts = str(int(time.time()))
    signature = serialization.load_pem_private_key(key.encode(), None).sign(
        f"{ts}\nnonce\n{raw}\n".encode(), padding.PKCS1v15(), hashes.SHA256()
    )
    return dict(
        raw_body=raw,
        headers={
            "wechatpay-timestamp": ts,
            "wechatpay-nonce": "nonce",
            "wechatpay-signature": base64.b64encode(signature).decode(),
        },
    )


def test_signed_refund_notice(paid):
    db, order, _ = paid
    refund = setup_refund(paid)
    private, public = pem_pair()
    cfg = wechat_settings(public)
    cfg.commerce_online_enabled = True
    cfg.commerce_payment_mode = "wechat"
    commerce.set_payment_mode(db, "wechat", order.user_id)
    data = dict(
        mchid=cfg.wechat_pay_mch_id,
        transaction_id="trade",
        out_trade_no=order.order_no,
        out_refund_no="RF1",
        refund_id="ref1",
        refund_status="SUCCESS",
        amount=dict(total=order.amount_cents, refund=order.amount_cents),
    )
    for bad in [
        dict(transaction_id="other"),
        dict(out_trade_no="other"),
        dict(refund_id="other"),
        dict(amount=dict(total=order.amount_cents, refund=True)),
        dict(amount=dict(total=1, refund=1)),
    ]:
        with pytest.raises(ApiError):
            commerce.handle_webhook(db, cfg, "wechat", **signed_notice(private, cfg, data | bad))
        db.rollback()
    assert order.refunded_cents == 0
    for event in ["event1", "event1", "event2"]:
        assert commerce.handle_webhook(
            db, cfg, "wechat", **signed_notice(private, cfg, data, event)
        )["received"]
    assert refund.status == "success" and order.refunded_cents == order.amount_cents
    assert (
        db.query(CommerceLedger).filter_by(refund_id=refund.id, account="membership").count() == 1
    )


def test_alipay_notification_requires_query(paid, monkeypatch):
    db, order, _ = paid
    row = setup_refund(paid, "alipay")
    private, public = pem_pair()
    settings = SimpleNamespace(
        alipay_app_id="app",
        alipay_private_key=private,
        alipay_public_key=public,
        commerce_payment_mode="alipay",
        commerce_online_enabled=True,
    )
    commerce.set_payment_mode(db, "alipay", order.user_id)
    params = dict(
        app_id="app",
        notify_id="ali",
        trade_no="trade",
        trade_status="TRADE_SUCCESS",
        out_biz_no="RF1",
        out_trade_no=order.order_no,
        total_amount="19.00",
        refund_fee="19.00",
    )
    params["sign"] = pa.AlipayAdapter(settings)._sign(params)
    calls = []

    def query(self, refund_no, *, order_no):
        calls.append((refund_no, order_no))
        return pa.RefundResult("alipay", refund_no, "trade", "success", 1900, {})

    monkeypatch.setattr(pa.AlipayAdapter, "query_refund", query)
    for _ in range(2):
        commerce.handle_webhook(db, settings, "alipay", params=params)
    assert calls == [("RF1", order.order_no)]
    assert row.status == "success" and order.refunded_cents == 1900


def test_timeout_does_not_resend(paid, monkeypatch):
    db, order, _ = paid
    row = setup_refund(paid)
    row.status = "requested"
    row.provider_refund_no = ""
    db.commit()
    calls = []

    def send(*args):
        calls.append(args)
        raise pa.PaymentError("timeout")

    monkeypatch.setattr(pa, "adapter_for", lambda *a: SimpleNamespace(create_refund=send))
    for status in [503, 409]:
        with pytest.raises(ApiError) as exc:
            commerce.review_refund(db, None, SimpleNamespace(id=order.user_id), "RF1", "approve")
        assert exc.value.status == status
    assert len(calls) == 1 and row.status == "processing" and not order.refunded_cents


@pytest.mark.parametrize(
    "problem",
    [
        "amount",
        "currency",
        "unverified",
        "missing_paid_at",
        "timestamp_mismatch",
        "before_order",
        "future_payment",
        "ambiguous",
        "owner",
        "unpaid",
    ],
)
def test_refund_requires_one_verified_original_payment(paid, monkeypatch, problem):
    db, order, payment = paid
    row = setup_refund(paid)
    row.status = "requested"
    row.reviewer_id = None
    row.provider_refund_no = ""
    if problem == "amount":
        payment.amount_cents -= 1
    elif problem == "currency":
        payment.currency = "USD"
    elif problem == "unverified":
        payment.verified_at = None
    elif problem == "missing_paid_at":
        order.paid_at = None
    elif problem == "timestamp_mismatch":
        payment.verified_at = order.paid_at - timedelta(seconds=1)
        order.created_at = payment.verified_at - timedelta(seconds=1)
    elif problem == "before_order":
        order.paid_at = payment.verified_at = order.created_at - timedelta(seconds=1)
    elif problem == "future_payment":
        order.paid_at = payment.verified_at = commerce.utcnow() + timedelta(days=1)
    elif problem == "owner":
        row.user_id = 1
        assert row.user_id != order.user_id
    elif problem == "unpaid":
        order.payment_status = "pending"
    else:
        db.add(
            CommercePayment(
                order_id=order.id,
                provider="wechat",
                provider_trade_no="other",
                amount_cents=order.amount_cents,
                currency=order.currency,
                status="paid",
                verified_at=payment.verified_at,
            )
        )
    db.commit()

    def forbidden(*args):
        pytest.fail("inconsistent local payment reached provider")

    monkeypatch.setattr(pa, "adapter_for", forbidden)
    reviewer = SimpleNamespace(id=1)
    with pytest.raises(ApiError) as caught:
        commerce.review_refund(db, None, reviewer, "RF1", "approve")
    assert caught.value.status == 409
    db.rollback()
    assert row.status == "requested" and row.reviewer_id is None
    assert not order.refunded_cents
    row.status = "processing"
    row.reviewer_id = reviewer.id
    db.commit()
    with pytest.raises(ApiError) as caught:
        commerce.sync_refund(db, None, reviewer, "RF1")
    assert caught.value.status == 409
    db.rollback()
    event = pa.RefundNotice(
        "fixture",
        order.order_no,
        "trade",
        order.amount_cents,
        "RF1",
        "remote",
        row.amount_cents,
        "success",
    )
    with pytest.raises(ApiError) as caught:
        commerce._receive_refund(db, None, "wechat", event)
    assert caught.value.status == 409
    db.rollback()
    assert row.status == "processing" and not order.refunded_cents


def test_refund_rechecks_payment_after_transport(client, paid, monkeypatch):
    db, order, payment = paid
    row = setup_refund(paid)
    row.status = "requested"
    row.provider_refund_no = ""
    db.commit()
    payment_id = payment.id
    db.commit()

    def send(_order_no, refund_no, amount, *_args):
        with client.app.state.session_factory.begin() as other:
            other.get(CommercePayment, payment_id).verified_at = None
        return pa.RefundResult("wechat", refund_no, "remote", "success", amount, {})

    monkeypatch.setattr(pa, "adapter_for", lambda *a: SimpleNamespace(create_refund=send))
    with pytest.raises(ApiError) as caught:
        commerce.review_refund(db, None, SimpleNamespace(id=1), "RF1", "approve")
    assert caught.value.status == 409
    db.rollback()
    assert row.status == "processing" and not order.refunded_cents


def test_rejection_needs_no_channel_or_verified_payment(paid, monkeypatch):
    db, order, payment = paid
    row = setup_refund(paid)
    row.status = "requested"
    payment.verified_at = None
    db.commit()
    monkeypatch.setattr(pa, "adapter_for", lambda *a: pytest.fail("unexpected channel"))
    commerce.review_refund(db, None, SimpleNamespace(id=1), "RF1", "reject")
    assert row.status == "rejected" and not order.refunded_cents
