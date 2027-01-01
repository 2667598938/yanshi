from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest

from app.models.commerce import CommerceBill, CommerceCheck
from app.services.merchant_bills import FIELDS, MAX_BYTES, WX
from app.tests.test_commerce import h, login
from app.tests.test_commerce_notices import paid, setup_refund

ROOT = "/api/v1/admin/commerce/bills"
DAY = "2026-12-28"
STAMP = DAY + " 00:01:02"
URL = f"{ROOT}/wechat/{DAY}"


@pytest.fixture
def admin(client, monkeypatch):
    monkeypatch.setattr("app.services.merchant_bills.utcnow", lambda: datetime(2026, 12, 29))
    s = client.app.state.settings
    s.wechat_pay_app_id = "app"
    s.wechat_pay_mch_id = "123"
    return h(login(client, "admin@test.com", "Admin2028")["access_token"])


def statement(order, trade="trade", amount="19.00", fee="0.11001"):
    return f"{STAMP},app,123,SUCCESS,{order},{trade},,,CNY,{amount},0,{fee}\n"


def upload(client, admin, rows, url=URL):
    return client.post(url, headers=admin, content=(FIELDS + "\n" + rows).encode())


def completed_refund(paid):
    _, order, payment = paid
    refund = setup_refund(paid)
    refund.status = "success"
    refund.completed_at = order.paid_at = datetime(2026, 12, 27, 16, 1, 2)
    payment.verified_at = order.paid_at
    order.created_at = order.paid_at - timedelta(minutes=1)
    order.status = payment.status = "refunded"
    order.refunded_cents = 1900
    return refund


def test_native_statement_refund_replay_and_separation(client, paid, admin):
    db, order, _ = paid
    completed_refund(paid)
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
    payment.verified_at = order.paid_at
    order.created_at = order.paid_at - timedelta(minutes=1)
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


def test_inconsistent_success_amount_rejects_entire_statement(client, admin):
    first = statement("YS1")
    second = statement("YS2", trade="trade2")
    for invalid in ("0.01", "19", "-1", "not-a-number"):
        bad = second.replace(",0,", f",{invalid},")
        response = upload(client, admin, first + bad)
        assert response.status_code == 400 and "第 3 行" in response.text
    with client.app.state.session_factory() as db:
        assert db.query(CommerceBill).count() == db.query(CommerceCheck).count() == 0
    for index, zero in enumerate(("", "0", "0.0", "0.00")):
        row = statement(f"YS{index}").replace(",0,", f",{zero},")
        assert upload(client, admin, row).is_success


def test_native_fee_footer_has_unambiguous_columns(client, admin):
    header = FIELDS.replace("渠道交易号", "微信订单号")
    prefix = header + "\n" + statement("YS1")
    for footer in (
        "总交易单数,总手续费,总手续费\n1,999,0.11001\n",
        "总交易单数, 总手续费 ,总手续费\n1,999,0.11001\n",
        "总交易单数, 总手续费 \n1,999\n",
    ):
        assert (
            client.post(URL, headers=admin, content=(prefix + footer).encode()).status_code == 400
        )
    with client.app.state.session_factory() as db:
        assert db.query(CommerceBill).count() == db.query(CommerceCheck).count() == 0
    valid = prefix + "总交易单数, 总手续费 \n1,0.11001\n"
    assert client.post(URL, headers=admin, content=valid.encode()).is_success


@pytest.mark.parametrize(
    "fault, payment_status",
    [
        ("unverified_payment", "mismatch"),
        ("wrong_refund_owner", "matched"),
        ("verification_drift", "mismatch"),
        ("before_order", "mismatch"),
        ("future_payment", "mismatch"),
        ("early_refund", "matched"),
        ("future_refund", "matched"),
        ("unrecorded_amount", "matched"),
    ],
)
def test_statement_cannot_establish_missing_local_proof(
    client, paid, admin, fault, payment_status, monkeypatch
):
    from app.models import User

    db, order, payment = paid
    refund = completed_refund(paid)
    if fault == "unverified_payment":
        payment.verified_at = None
    elif fault == "verification_drift":
        payment.verified_at -= timedelta(seconds=1)
    elif fault == "before_order":
        order.created_at = order.paid_at + timedelta(seconds=1)
    elif fault == "future_payment":
        now = order.paid_at - timedelta(seconds=1)
        monkeypatch.setattr("app.services.merchant_bills.utcnow", lambda: now)
    elif fault == "early_refund":
        refund.completed_at = order.paid_at - timedelta(seconds=1)
    elif fault == "future_refund":
        now = order.paid_at
        refund.completed_at = now + timedelta(seconds=1)
        monkeypatch.setattr("app.services.merchant_bills.utcnow", lambda: now)
    elif fault == "unrecorded_amount":
        order.refunded_cents = 0
    else:
        refund.user_id = db.query(User).filter_by(email="admin@test.com").one().id
        assert refund.user_id != order.user_id
    db.commit()

    def original_records():
        return (
            payment.verified_at,
            order.created_at,
            order.paid_at,
            refund.completed_at,
            payment.status,
            refund.user_id,
            refund.status,
            refund.amount_cents,
            order.refunded_cents,
            order.status,
        )

    before = original_records()
    rows = statement(order.order_no) + (
        f"{STAMP},app,123,REFUND,{order.order_no},trade,RF1,ref1,CNY,19,19,-0.11\n"
    )
    result = upload(client, admin, rows)
    assert result.is_success, result.text
    path = f"{ROOT}/{result.json()['data']['id']}"
    report = client.get(path, headers=admin).json()["data"]
    items = {item["refund_no"]: item for item in report["items"]}
    assert items["RF1"]["status"] == "mismatch"
    assert items[""]["status"] == payment_status
    review = "/api/v1/admin/commerce/checks/" + items["RF1"]["subject"] + "/review"
    assert client.post(review, headers=admin, json={"note": "合成异常待核"}).is_success
    db.refresh(payment)
    db.refresh(refund)
    db.refresh(order)
    assert original_records() == before
