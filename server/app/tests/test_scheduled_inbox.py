from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import Message
from app.services import scheduled_inbox
from app.tests.test_marketing import create_campaign
from app.tests.test_marketing import publish as launch
from app.tests.test_notices import create_notice, h, login, member, publish
from app.time import utcnow


@pytest.fixture
def access(client):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    user = member(client, admin, "target@test.com")
    return admin, h(user["access_token"]), user["user"]["id"]


def test_scheduled_and_private(client, access, monkeypatch):
    ah, uh, uid = access
    start = utcnow() + timedelta(hours=1)
    opts = dict(starts_at=start.isoformat() + "Z", audience="user", audience_value=[uid, 9999])
    n = create_notice(client, ah, **opts)
    c = create_campaign(client, ah, **opts)
    assert publish(client, ah, n["id"])["notified_users"] == 0
    assert launch(client, ah, c["id"])["notified_users"] == 0
    sessions = client.app.state.session_factory
    assert scheduled_inbox.deliver_due(sessions) == 0
    monkeypatch.setattr(scheduled_inbox, "utcnow", lambda: start)
    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(scheduled_inbox.deliver_due, [sessions, sessions])) == 2
    assert scheduled_inbox.deliver_due(sessions) == 0
    with sessions() as db:
        rows = db.scalars(select(Message).where(Message.kind.in_(["notice", "campaign"]))).all()
        assert len(rows) == 2 and {x.user_id for x in rows} == {uid}
    assert launch(client, ah, c["id"])["notified_users"] == 0
    assert publish(client, ah, n["id"])["notified_users"] == 0
    monkeypatch.setattr("app.services.notices.utcnow", lambda: start)
    monkeypatch.setattr("app.services.marketing.utcnow", lambda: start)
    for path in ["notices/active", "marketing/campaigns"]:
        obj = client.get("/api/v1/" + path, headers=uh).json()["data"][0]
        assert "audience_value" not in obj and "config" not in obj and "budget_cents" not in obj


def test_silent_pause_revoke_and_edit(client, access, monkeypatch):
    ah, _, _ = access
    start = utcnow() + timedelta(hours=1)
    opts = dict(starts_at=start.isoformat() + "Z")
    n = create_notice(client, ah, **opts)
    c = create_campaign(client, ah, **opts)
    publish(client, ah, n["id"])
    launch(client, ah, c["id"])
    notice = f"/api/v1/admin/notices/{n['id']}"
    campaign = f"/api/v1/admin/marketing/campaigns/{c['id']}"
    assert client.post(notice + "/revoke", headers=ah).status_code == 200
    assert (
        client.post(campaign + "/status", headers=ah, json={"status": "paused"}).status_code == 200
    )
    monkeypatch.setattr(scheduled_inbox, "utcnow", lambda: start)
    assert scheduled_inbox.deliver_due(client.app.state.session_factory) == 0
    for path in (notice, campaign):
        assert (
            client.patch(path, headers=ah, json={"ends_at": utcnow().isoformat()}).status_code
            == 400
        )
        assert client.patch(path, headers=ah, json={"expected_version": 1}).status_code == 409
        r = client.patch(
            path, headers=ah, json={"starts_at": None, "send_inbox": False, "title": "静默更新"}
        )
        assert r.status_code == 200, r.text
        assert r.json()["data"]["starts_at"] is None and r.json()["data"]["inbox_state"] == "off"
    assert publish(client, ah, n["id"])["notified_users"] == 0
    assert launch(client, ah, c["id"])["notified_users"] == 0
    assert scheduled_inbox.deliver_due(client.app.state.session_factory) == 0
