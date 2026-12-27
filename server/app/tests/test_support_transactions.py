"""工单变更、站内通知与审计必须同成同败。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import select

from app.models import Audit, Message, SupportMessage, SupportShift, SupportTicket
from app.modules.support.routes import support
from app.tests.test_group_v1 import headers
from app.tests.test_marketing import h, member

TICKETS = "/api/v1/support/tickets"
ADMIN = "/api/v1/admin/support"
REQUEST = {"subject": "学习记录", "description": "请协助核对记录"}


def _actors(client):
    admin = headers(client)
    owner = h(member(client, admin, "service@test.invalid")["access_token"])
    return admin, owner


def _no_audit(*args, **kwargs):
    raise RuntimeError("audit unavailable")


def test_support_audited_lifecycle(client):
    admin, owner = _actors(client)
    created = client.post(TICKETS, headers=owner, json=REQUEST)
    number = created.json()["data"]["ticket_no"]
    user_path = f"{TICKETS}/{number}"
    path = f"{ADMIN}/tickets/{number}"
    assert client.post(user_path + "/messages", headers=owner, json={"body": "补充信息"}).is_success
    assert client.post(path + "/messages", headers=admin, json={"body": "已受理"}).is_success
    assert client.patch(path, headers=admin, json={"status": "resolved"}).is_success
    assert client.post(user_path + "/rating", headers=owner, json={"rating": 2}).is_success
    assert client.post(
        path + "/follow-up", headers=admin, json={"status": "done", "note": "已回访"}
    ).is_success
    assert client.post(ADMIN + "/shifts/clock-in", headers=admin, json={}).is_success
    assert client.post(ADMIN + "/shifts/clock-out", headers=admin).is_success
    with client.app.state.session_factory() as db:
        actions = db.scalars(
            select(Audit.action).where(Audit.action.like("support.%")).order_by(Audit.id)
        ).all()
        assert actions == [
            "support.ticket.create",
            "support.ticket.reply",
            "support.ticket.admin_reply",
            "support.ticket.update",
            "support.ticket.rate",
            "support.ticket.follow_up",
            "support.shift.clock_in",
            "support.shift.clock_out",
        ]


def test_support_create_and_clock_rollback(client, monkeypatch):
    admin, owner = _actors(client)
    monkeypatch.setattr(support, "audit", _no_audit)
    for url, actor, body in [(TICKETS, owner, REQUEST), (ADMIN + "/shifts/clock-in", admin, {})]:
        with pytest.raises(RuntimeError, match="audit unavailable"):
            client.post(url, headers=actor, json=body)
    with client.app.state.session_factory() as db:
        assert (db.query(SupportTicket).count(), db.query(SupportShift).count()) == (0, 0)


def test_support_reply_rollback(client, monkeypatch):
    admin, owner = _actors(client)
    number = client.post(TICKETS, headers=owner, json=REQUEST).json()["data"]["ticket_no"]
    url = f"{ADMIN}/tickets/{number}/messages"
    with monkeypatch.context() as patch:
        patch.setattr(support, "audit", _no_audit)
        with pytest.raises(RuntimeError, match="audit unavailable"):
            client.post(url, headers=admin, json={"body": "正在核查"})
    with client.app.state.session_factory() as db:
        ticket = db.query(SupportTicket).one()
        assert (
            db.query(SupportMessage).count(),
            db.query(Message).filter_by(kind="support").count(),
            ticket.status,
            ticket.first_response_at,
            ticket.assignee_id,
        ) == (0, 0, "open", None, None)
    assert client.post(url, headers=admin, json={"body": "正在核查"}).is_success
    with client.app.state.session_factory() as db:
        assert (
            db.query(SupportMessage).count()
            == db.query(Message).filter_by(kind="support").count()
            == 1
        )
        assert db.query(Audit).filter_by(action="support.ticket.admin_reply").count() == 1


def test_support_follow_up_is_private_and_atomic(client, monkeypatch):
    admin, owner = _actors(client)
    number = client.post(TICKETS, headers=owner, json=REQUEST).json()["data"]["ticket_no"]
    path = f"{ADMIN}/tickets/{number}"
    user_path = f"{TICKETS}/{number}"
    assert client.patch(path, headers=admin, json={"status": "closed"}).is_success
    assert client.post(user_path + "/rating", headers=owner, json={"rating": 1}).is_success
    private = {"status": "done", "note": "仅供客服交班"}
    result = client.post(path + "/follow-up", headers=admin, json=private).json()["data"]
    assert result["follow_up_note"] == private["note"] and result["followed_up_by"]
    for row in [
        client.get(user_path, headers=owner).json()["data"],
        client.get(TICKETS, headers=owner).json()["data"][0],
    ]:
        assert row["follow_up_status"] == "done"
        assert not row.get("follow_up_note") and not row.get("followed_up_by")
    monkeypatch.setattr(support, "audit", _no_audit)
    with pytest.raises(RuntimeError, match="audit unavailable"):
        client.patch(path, headers=admin, json={"status": "open"})
    after = client.get(path, headers=admin).json()["data"]
    assert (after["status"], after["rating"], after["follow_up_note"]) == (
        "closed",
        1,
        private["note"],
    )


def test_support_concurrent_shifts(client):
    admin = headers(client)
    for action in ["clock-in", "clock-out"]:
        gate = Barrier(2)

        def send(_, action=action, gate=gate):
            gate.wait(timeout=10)
            return client.post(f"{ADMIN}/shifts/{action}", headers=admin, json={}).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(send, range(2))) == [200, 409]
    with client.app.state.session_factory() as db:
        assert db.query(SupportShift).one().ended_at is not None
