from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.models.commerce import CommerceCheck
from app.services import commerce_checks as checks
from app.services import payment_adapters as pa
from app.tests.test_commerce import h, login
from app.tests.test_commerce_notices import paid, setup_refund
from app.time import utcnow


@pytest.mark.parametrize(
    "case", ["matched", "missing_payment", "mismatch", "unavailable", "fulfillment"]
)
def test_query_only(client, paid, monkeypatch, case):
    db, order, payment = paid
    settings = client.app.state.settings
    sessions = client.app.state.session_factory
    day = utcnow().date() - timedelta(days=1)
    payment.provider = "wechat"
    payment.created_at = utcnow() - timedelta(days=1)
    if case == "missing_payment":
        payment.status = "pending"
    if case == "fulfillment":
        order.fulfillment_status = "pending"
    db.commit()
    calls = []

    def query(no):
        calls.append(no)
        if case == "unavailable":
            raise pa.PaymentError("private provider error")
        return pa.WebhookEvent(
            "ev",
            no,
            payment.provider_trade_no,
            1 if case == "mismatch" else 1900,
            "CNY",
            True,
            dict(trade_state="SUCCESS"),
        )

    monkeypatch.setattr(pa, "adapter_for", lambda *a: SimpleNamespace(query=query))
    checks.daily(sessions, settings)
    assert not calls
    settings.commerce_reconciliation_enabled = True
    checks.daily(sessions, settings)
    checks.daily(sessions, settings)
    assert calls == [order.order_no]
    result = checks.report(db, day)
    assert result["counts"] == {case: 1} and result["total"] == 1
    assert "private provider" not in str(result)
    db.refresh(order)
    assert order.refunded_cents == 0
    assert order.fulfillment_status == ("pending" if case == "fulfillment" else "done")


def test_check_review_export_and_lease(client, paid, monkeypatch):
    db, order, _payment = paid
    row = setup_refund(paid, "alipay")
    day = row.created_at.date()
    base = "/api/v1/admin/commerce/checks"
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    user = h(login(client, "buyer@test.com", "Friend2028")["access_token"])
    assert client.get(f"{base}/export?day={day}", headers=user).status_code == 403
    assert client.post(f"{base}/run/{day}", headers=admin).status_code == 409
    settings = client.app.state.settings
    settings.commerce_reconciliation_enabled = True
    with client.app.state.session_factory() as worker:
        claimed = checks._claim(worker, day, "refund")
    assert claimed and checks._claim(db, day, "refund") is None
    record = db.get(CommerceCheck, claimed[0])
    record.checked_at -= timedelta(minutes=10)
    db.commit()

    def query(no, *, order_no):
        assert order_no == order.order_no
        return pa.RefundResult("alipay", no, "trade", "success", 1900, {})

    monkeypatch.setattr(
        pa,
        "adapter_for",
        lambda *a: SimpleNamespace(
            query_refund=query,
            query=lambda no: pa.WebhookEvent(
                "ev", no, "trade", 1900, "CNY", True, dict(trade_status="TRADE_SUCCESS")
            ),
        ),
    )
    r = client.post(f"{base}/run/{day}", headers=admin)
    assert r.json()["data"]["count"] == 2, r.text
    data = client.get(f"{base}?day={day}", headers=admin).json()["data"]
    assert data["counts"] == {"matched": 1, "mismatch": 1}
    assert data["items"][0]["refund_no"] == "RF1"
    for status in [200, 409]:
        assert (
            client.post(
                f"{base}/{claimed[0]}/review", headers=admin, json={"note": "=unsafe()"}
            ).status_code
            == status
        )
    csv = client.get(f"{base}/export?day={day}", headers=admin)
    assert csv.status_code == 200 and "'=unsafe()" in csv.text and "RF1" in csv.text
    assert csv.headers["cache-control"] == "no-store"
    db.refresh(row)
    assert row.status == "processing" and order.refunded_cents == 0
