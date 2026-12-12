"""Fresh-session verification; no real notifications leave the fixture."""

import pytest
from sqlalchemy import event, select

from app.models import Audit, Message, Notice
from app.tests.conftest import login
from app.tests.test_notices import create_notice, h, member, publish


def test_committed_actions_retries_and_target_scope(client):
    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    target = member(client, ah, "target@test.invalid")
    outside = member(client, ah, "outside@test.invalid")
    n = create_notice(client, ah, audience="user", audience_value=[target["user"]["id"]])
    base = f"/api/v1/admin/notices/{n['id']}"
    assert client.patch(base, headers=ah, json={"title": "合成更新"}).status_code == 200
    assert client.post(base + "/publish", headers=h(outside["access_token"])).status_code == 403
    sent = publish(client, ah, n["id"])
    again = publish(client, ah, n["id"])
    assert sent["notified_users"] == 1 and again["notified_users"] == 0
    assert again["version"] == sent["version"]
    for _ in range(2):
        assert client.post(base + "/revoke", headers=ah).status_code == 200
    with client.app.state.session_factory() as db:
        entries = db.scalars(
            select(Audit).where(Audit.action.like("admin.notice.%")).order_by(Audit.id)
        ).all()
        assert [e.action for e in entries] == [
            "admin.notice.create",
            "admin.notice.update",
            "admin.notice.publish",
            "admin.notice.revoke",
        ]
        assert all(e.actor_id and str(n["id"]) in e.detail for e in entries)
        assert db.get(Notice, n["id"]).status == "revoked"
        assert db.scalars(select(Message.user_id).where(Message.notice_id == n["id"])).all() == [
            target["user"]["id"]
        ]


@pytest.mark.parametrize("action", ["create", "update", "publish", "revoke"])
def test_failed_audit_rolls_back_state_and_fanout(client, action):
    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    target = member(client, ah, "rollback@test.invalid")
    n = (
        None
        if action == "create"
        else create_notice(client, ah, audience="user", audience_value=[target["user"]["id"]])
    )
    if action == "revoke":
        n = publish(client, ah, n["id"])
    path = "/api/v1/admin/notices"

    def fail(_mapper, _conn, obj):
        if obj.action == "admin.notice." + action:
            raise RuntimeError("synthetic audit failure")

    event.listen(Audit, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError, match="synthetic audit failure"):
            if action == "create":
                create_notice(client, ah)
            elif action == "update":
                client.patch(f"{path}/{n['id']}", headers=ah, json={"title": "不应保存"})
            else:
                client.post(f"{path}/{n['id']}/{action}", headers=ah)
    finally:
        event.remove(Audit, "before_insert", fail)
    with client.app.state.session_factory() as db:
        if action == "create":
            assert db.scalar(select(Notice.id)) is None
        else:
            actual = db.get(Notice, n["id"])
            assert (actual.title, actual.status, actual.version) == (
                n["title"],
                n["status"],
                n["version"],
            )
            deliveries = db.scalars(
                select(Message.user_id).where(Message.notice_id == n["id"])
            ).all()
            assert deliveries == ([target["user"]["id"]] if action == "revoke" else [])
        assert not db.scalars(select(Audit).where(Audit.action == "admin.notice." + action)).all()
