from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest

from app.models import Audit, EmailJob, Message, User
from app.models.operations import CommerceManualLedger, CommerceManualOrder, RenewalReceipt
from app.routers import admin
from app.serializers import iso
from app.tests.conftest import login
from app.tests.test_operations import h, member
from app.time import utcnow


def test_renew_authorization(client, monkeypatch):
    headers = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    recipient = h(member(client, headers)["access_token"])
    session = client.app.state.session_factory
    with session() as db:
        user = db.query(User).filter_by(email="manual@test.com").one()
        uid = user.id
        user.vip_permanent = True
        db.commit()
    url = f"/api/v1/admin/members/{uid}"
    key = str(uuid4())
    path = f"{url}/renewals/{key}"
    body = dict(
        vip_action="renew",
        vip_days=30,
        note="确认历史会员转期",
        request_id=key,
        expected_vip_until=None,
        expected_vip_permanent=True,
    )

    def renew(**changes):
        return client.put(url, headers=headers, json=body | changes)

    assert renew(request_id=None).status_code == 400
    assert renew(expected_vip_permanent=False).status_code == 409

    def fail(*args, **kwargs):
        raise RuntimeError("audit failure")

    with monkeypatch.context() as patch:
        patch.setattr(admin, "audit", fail)
        with pytest.raises(RuntimeError, match="audit failure"):
            renew()
    with session() as db:
        assert db.get(User, uid).vip_permanent
        assert db.get(RenewalReceipt, key) is None
        assert db.query(Message).filter_by(dedupe_key=f"renew:{key}").count() == 0
    start = Barrier(2)

    def submit():
        start.wait(timeout=10)
        response = renew()
        assert response.status_code == 200, response.text
        return response.json()["data"]["renewal"]

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        first, second = [f.result(timeout=25) for f in futures]
    assert first == second == client.get(path, headers=headers).json()["data"]
    assert client.get(path, headers=recipient).status_code == 403
    assert renew(vip_days=31).status_code == 409
    assert renew(request_id=str(uuid4())).status_code == 409
    with session() as db:
        message = db.query(Message).filter_by(dedupe_key=f"renew:{key}").one()
        assert db.query(EmailJob).filter_by(message_id=message.id).count() == 1
        assert db.query(Audit).filter_by(action="admin.update_member", user_id=uid).count() == 1
    next_result = renew(
        request_id=str(uuid4()),
        expected_vip_permanent=False,
        expected_vip_until=first["renewed_until"],
    )
    assert next_result.status_code == 200, next_result.text
    assert next_result.json()["data"]["vip_until"] != first["renewed_until"]
    assert renew().json()["data"]["renewal"] == first


def _renewal_payload(expected, days=7):
    return {
        "vip_action": "renew",
        "vip_days": days,
        "note": "确认本次续期",
        "request_id": str(uuid4()),
        "expected_vip_until": iso(expected),
        "expected_vip_permanent": False,
    }


def test_renewal_at_date_limit(client):
    headers = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    uid = member(client, headers)["user"]["id"]
    session = client.app.state.session_factory
    previous = datetime.max - timedelta(days=1)
    with session.begin() as db:
        db.get(User, uid).vip_until = previous
    url = f"/api/v1/admin/members/{uid}"
    body = _renewal_payload(previous, days=1)

    def renew(**changes):
        return client.put(url, headers=headers, json=body | changes)

    receipt = renew().json()["data"]["renewal"]
    assert receipt["renewed_until"] == iso(datetime.max)
    assert renew().json()["data"]["renewal"] == receipt
    assert renew(vip_days=2).status_code == 409
    assert renew(request_id=str(uuid4())).status_code == 409
    for invalid in (iso(datetime.max), "9999-12-31T23:59:59-01:00"):
        result = renew(request_id=str(uuid4()), expected_vip_until=invalid)
        assert result.status_code == 400
        assert result.json()["code"] == 40001
    with session() as db:
        assert db.get(User, uid).vip_until == datetime.max
        assert db.query(RenewalReceipt).one().request_id == body["request_id"]
        assert db.query(Audit).filter_by(action="admin.update_member", user_id=uid).count() == 1
        assert db.query(Message).filter_by(user_id=uid, kind="vip").count() == 1


def test_renewal_is_bound_to_admin_and_member(client):
    headers = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    uid = member(client, headers)["user"]["id"]
    other = member(client, headers, "other-admin@test.com")
    other_headers = h(other["access_token"])
    other_uid = member(client, headers, "other-member@test.com")["user"]["id"]
    session = client.app.state.session_factory
    with session.begin() as db:
        db.get(User, other["user"]["id"]).role = "admin"
    body = _renewal_payload(None)
    key = body["request_id"]
    url = f"/api/v1/admin/members/{uid}"
    assert client.put(url, headers=headers, json=body).is_success
    for actor, target in ((other_headers, uid), (headers, other_uid)):
        path = f"/api/v1/admin/members/{target}"
        assert client.get(f"{path}/renewals/{key}", headers=actor).status_code == 404
        assert client.put(path, headers=actor, json=body).status_code == 409
    with session() as db:
        assert db.get(User, other_uid).vip_until is None
        receipt = db.query(RenewalReceipt).one()
        audit = db.query(Audit).filter_by(action="admin.update_member").one()
        assert (receipt.actor_id, receipt.user_id) == (audit.actor_id, audit.user_id)
        assert receipt.user_id == uid


def test_renew_expired_member_with_existing_order(client):
    headers = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    buyer = member(client, headers)
    uid = buyer["user"]["id"]
    session = client.app.state.session_factory
    expired = utcnow() - timedelta(days=20)
    with session.begin() as db:
        db.get(User, uid).vip_until = expired
    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=h(buyer["access_token"]),
        json={"sku": "vip_monthly", "idempotency_key": "pending-renewal-order"},
    ).json()["data"]
    transition = f"/api/v1/admin/commerce/manual-orders/{order['order_no']}/transition"
    assert client.post(transition, headers=headers, json={"action": "confirm"}).is_success
    url = f"/api/v1/admin/members/{uid}"
    body = _renewal_payload(expired)
    start = utcnow()
    first = client.put(url, headers=headers, json=body).json()["data"]["renewal"]
    with session() as db:
        until = db.get(User, uid).vip_until
        assert start <= until - timedelta(days=7) <= utcnow()
        assert db.query(CommerceManualOrder).one().status == "confirmed"
        assert db.query(CommerceManualLedger).count() == 0
    assert client.post(transition, headers=headers, json={"action": "fulfill"}).is_success
    replay = client.put(url, headers=headers, json=body).json()["data"]
    assert replay["renewal"] == first
    assert replay["vip_until"] == iso(until + timedelta(days=30))
    with session() as db:
        assert db.query(CommerceManualOrder).one().status == "fulfilled"
        assert db.query(CommerceManualLedger).filter_by(account="membership").one().units == 30
        assert db.query(RenewalReceipt).one().renewed_until == until


def test_receipt_downgrade_guard(tmp_path, monkeypatch):
    from pathlib import Path

    from alembic.config import Config
    from sqlalchemy import create_engine

    from alembic import command

    root = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "receipts.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "16ab782bad16")
    command.downgrade(config, "-1")
    command.upgrade(config, "16ab782bad16")
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO vip_renewal_receipts VALUES ('key',1,2,'digest','2026-01-01 00:00:00')"
        )
    with pytest.raises(RuntimeError, match="拒绝降级"):
        command.downgrade(config, "-1")
    with engine.connect() as conn:
        assert (
            conn.exec_driver_sql("SELECT request_id FROM vip_renewal_receipts").scalar_one()
            == "key"
        )
        assert (
            conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            == "16ab782bad16"
        )
    engine.dispose()
