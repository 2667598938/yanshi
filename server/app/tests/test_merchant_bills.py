from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest

from app.models.commerce import (
    CommerceBill,
    CommerceCheck,
    CommerceOrder,
    CommercePayment,
    CommerceRefund,
)
from app.modules.commerce.services.merchant_bills import FIELDS, MAX_BYTES, WX
from app.tests.test_commerce import _make_paid_sandbox_membership, h, login, member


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


ROOT = "/api/v1/admin/commerce/bills"
DAY = "2026-12-28"
STAMP = DAY + " 00:01:02"
URL = f"{ROOT}/wechat/{DAY}"


@pytest.fixture
def admin(client):
    s = client.app.state.settings
    s.wechat_pay_app_id = "app"
    s.wechat_pay_mch_id = "123"
    return h(login(client, "admin@test.com", "Admin2028")["access_token"])


def statement(order, trade="trade", amount="19.00", fee="0.11001"):
    return f"{STAMP},app,123,SUCCESS,{order},{trade},,,CNY,{amount},0,{fee}\n"


def upload(client, admin, rows, url=URL):
    return client.post(url, headers=admin, content=(FIELDS + "\n" + rows).encode())


def test_native_statement_refund_replay_and_separation(client, paid, admin):
    db, order, payment = paid
    refund = setup_refund(paid)
    refund.status = "success"
    refund.completed_at = order.paid_at = datetime(2026, 12, 27, 16, 1, 2)
    order.status = payment.status = "refunded"
    order.refunded_cents = 1900
    db.commit()
    header = FIELDS
    for k, v in WX.items():
        header = header.replace(v, k)
    rows = (
        statement(order.order_no)
        + f"{STAMP},app,123,REFUND,{order.order_no},trade,RF1,ref1,CNY,19,19,-0.11\n"
    )
    text = (
        header
        + ",用户标识\r\n"
        + "".join("`" + s.replace(",", ",`") + ",secret-buyer\r\n" for s in rows.splitlines())
        + "总交易单数,总手续费\r\n`2,`0.00001\r\n"
    )

    damaged = text.replace("0.00001", "0.00002")
    assert client.post(URL, headers=admin, content=damaged.encode()).status_code == 400

    def send(_):
        res = client.post(URL, headers=admin, content=text.encode("utf-8-sig"))
        assert res.status_code == 200, res.text
        return res.json()["data"]

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(send, range(2))
    assert first == second and first["fee_yuan"] == "0.00001"
    assert first["payment_cents"] == first["refund_cents"] == 1900
    assert db.query(CommerceBill).count() == 1 and db.query(CommerceCheck).count() == 2
    path = f"{ROOT}/{first['id']}"
    data = client.get(path, headers=admin).json()["data"]
    assert data["counts"] == {"matched": 2} and "secret-buyer" not in str(data)
    export = client.get(path + "/export", headers=admin)
    assert "手续费" in export.text and "RF1" in export.text and "secret-buyer" not in export.text
    assert export.headers["cache-control"] == "no-store"
    signed = client.get("/api/v1/admin/commerce/checks?day=" + DAY, headers=admin).json()["data"]
    assert not signed["items"] and not signed["counts"]


def test_exceptions_and_permissions(client, paid, admin):
    db, order, payment = paid
    user = h(login(client, "buyer@test.com", "Friend2028")["access_token"])
    payment.provider = "alipay"
    payment.provider_trade_no = "trade"
    order.paid_at = datetime(2026, 12, 27, 16)
    db.commit()
    client.app.state.settings.alipay_app_id = "app"
    client.app.state.settings.alipay_seller_id = "123"
    url = f"{ROOT}/alipay/{DAY}"
    assert upload(client, user, statement("unknown"), url).status_code == 403
    for rows, expected in [
        (statement("unknown", "extra"), {"local_only": 1, "remote_only": 1}),
        (statement(order.order_no, fee=""), {"fee_unknown": 1}),
        (statement(order.order_no, amount="18.99"), {"mismatch": 1}),
        (statement(order.order_no, "other"), {"mismatch": 1}),
        (statement(order.order_no) * 2, {"duplicate": 2}),
    ]:
        result = upload(client, admin, rows, url)
        assert result.status_code == 200, result.text
        batch = result.json()["data"]
        if "fee_unknown" in expected:
            assert batch["fee_yuan"] is None
        path = f"{ROOT}/{batch['id']}"
        report = client.get(path, headers=admin).json()["data"]
        assert report["counts"] == expected
    assert len(client.get(ROOT + "?day=" + DAY, headers=admin).json()["data"]) == 5
    for endpoint in [ROOT + "?day=" + DAY, path, path + "/export"]:
        assert client.get(endpoint, headers=user).status_code == 403
    review = "/api/v1/admin/commerce/checks/" + report["items"][0]["subject"] + "/review"
    for headers, status in [(user, 403), (admin, 200), (admin, 409)]:
        assert client.post(review, headers=headers, json={"note": "=manual"}).status_code == status
    assert "'=manual" in client.get(path + "/export", headers=admin).text
    db.refresh(order)
    assert order.refunded_cents == 0 and order.status == "fulfilled"


def test_atomic_rejection(client, admin):
    good = statement("YS1")
    for old, new in [
        ("app", "other"),
        ("123", "456"),
        (DAY, "2026-12-29"),
        ("CNY", "USD"),
        ("19.00", "1.001"),
        ("trade", "=cmd"),
        ("0.11001", "NaN"),
        ("SUCCESS", "CLOSED"),
    ]:
        r = upload(client, admin, good + good.replace(old, new))
        assert r.status_code == 400 and "第 3 行" in r.text
    assert client.post(URL, headers=admin, content=b"x" * (MAX_BYTES + 1)).status_code == 413
    assert upload(client, admin, good, f"{ROOT}/alipay/{DAY}").status_code == 409
    assert client.get(ROOT + "?day=" + DAY, headers=admin).json()["data"] == []
