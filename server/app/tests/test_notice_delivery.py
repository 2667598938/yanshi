"""公告发布、定向可见性、统计与审计同事务回归。"""

from datetime import timedelta

import pytest
from sqlalchemy import event, insert, select

from app.models import Audit, Message, Notice, User
from app.modules.notifications.routes import notice as routes
from app.tests.test_group_v1 import headers
from app.tests.test_notices import create_notice, h, member, publish
from app.tests.test_refund_integrity import race
from app.time import utcnow

ROOT = "/api/v1/admin/notices"
ACTIVE = "/api/v1/notices/active?placement=home"


def recipient(client, admin, name):
    auth = h(member(client, admin, f"{name}@example.invalid")["access_token"])
    return client.get("/api/v1/auth/me", headers=auth).json()["data"]["id"], auth


def test_notice_publish_once_and_keep_recipients_private(client):
    admin = headers(client)
    a, first = recipient(client, admin, "first")
    b, second = recipient(client, admin, "second")
    draft = create_notice(client, admin, audience="user", audience_value=[a, b, a])
    path = f"{ROOT}/{draft['id']}"
    assert client.post(path + "/publish", headers=first).status_code == 403

    def publish_once():
        return client.post(path + "/publish", headers=admin)

    results = race(publish_once)
    assert sorted(r.status_code for r in results) == [200, 409]
    assert publish_once().status_code == 409
    assert client.get(ROOT, headers=admin).json()["data"][0]["audience_value"] == [a, b, a]
    for auth in (first, second):
        row = client.get(ACTIVE, headers=auth).json()["data"][0]
        assert row["audience_value"] == [] and row["version"] == draft["version"] + 1
        assert row["message_id"]
    for _ in range(2):
        assert (
            client.post(f"/api/v1/messages/{row['message_id']}/read", headers=second).status_code
            == 200
        )
    stats = client.get(path + "/stats", headers=admin).json()["data"]
    assert stats["target_users"] == stats["delivered_users"] == 2
    assert stats["read_users"] == 1 and stats["read_rate"] == 50
    assert client.post(path + "/revoke", headers=admin).status_code == 200
    assert client.get(ACTIVE, headers=first).json()["data"] == []
    assert publish_once().status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(Message).filter_by(notice_id=draft["id"]).count() == 2
        actions = db.scalars(
            select(Audit.action).where(Audit.action.like("admin.notice.%")).order_by(Audit.id)
        ).all()
        assert actions == ["admin.notice.create", "admin.notice.publish", "admin.notice.revoke"]


def test_notice_audit_failure_rolls_back_all_recipients(client, monkeypatch):
    admin = headers(client)
    recipient(client, admin, "rollback")
    draft = create_notice(client, admin)
    path = f"{ROOT}/{draft['id']}"

    def fail(*args, **kwargs):
        raise RuntimeError("notice audit unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(routes, "audit", fail)
        with pytest.raises(RuntimeError, match="notice audit unavailable"):
            client.post(path + "/publish", headers=admin)
    with client.app.state.session_factory() as db:
        row = db.get(Notice, draft["id"])
        assert (
            row.status == "draft" and row.version == draft["version"] and row.published_at is None
        )
        assert db.query(Message).filter_by(notice_id=draft["id"]).count() == 0
    assert publish(client, admin, draft["id"])["notified_users"] == 1


def test_notice_window_patch_and_utc_echo(client):
    admin = headers(client)
    draft = create_notice(
        client, admin, starts_at="2027-01-01T12:00:00+08:00", ends_at="2027-01-01T06:00:00"
    )
    path = f"{ROOT}/{draft['id']}"
    for fields in [
        {"starts_at": "2027-01-01T07:00:00Z"},
        {"ends_at": "2027-01-01T04:00:00Z"},
        {"starts_at": "0001-01-01T00:00:00+08:00"},
    ]:
        assert client.patch(path, headers=admin, json=fields).status_code == 400
    assert draft["starts_at"] == "2027-01-01T04:00:00Z"
    data = client.patch(path, headers=admin, json={"starts_at": None}).json()["data"]
    assert data["ends_at"] == "2027-01-01T06:00:00Z" and data["starts_at"] is None
    assert data["version"] == draft["version"] + 1
    with client.app.state.session_factory() as db:
        assert db.query(Audit).filter_by(action="admin.notice.update").count() == 1


def test_notice_active_members_only(client):
    admin = headers(client)
    old, _ = recipient(client, admin, "old")
    new, _ = recipient(client, admin, "new")
    banned, _ = recipient(client, admin, "banned")
    with client.app.state.session_factory() as db:
        db.get(User, old).created_at = utcnow() - timedelta(days=9)
        db.get(User, old).vip_permanent = True
        db.get(User, banned).status = "banned"
        db.get(User, banned).vip_permanent = True
        db.commit()
    for audience, expected in [
        ("new_user", {new}),
        ("vip", {old}),
        ("all", {old, new}),
        ("user", set()),
    ]:
        draft = create_notice(client, admin, audience=audience, audience_value=[banned])
        assert publish(client, admin, draft["id"])["notified_users"] == len(expected)
        stats = client.get(f"{ROOT}/{draft['id']}/stats", headers=admin).json()["data"]
        assert stats["target_users"] == stats["delivered_users"] == len(expected)
        assert stats["read_rate"] == 0
        with client.app.state.session_factory() as db:
            assert (
                set(db.scalars(select(Message.user_id).where(Message.notice_id == draft["id"])))
                == expected
            )


def test_notice_delivery_reaches_last_member_without_per_user_select(client):
    admin = headers(client)
    with client.app.state.session_factory() as db:
        engine = db.get_bind()
        db.execute(
            insert(User),
            [
                dict(
                    email=f"member{n}@example.invalid", nickname=f"合成{n}", password_hash="unused"
                )
                for n in range(10001)
            ],
        )
        db.commit()
        last = db.scalar(select(User.id).order_by(User.id.desc()))
    counts = []
    for audience in ["user", "all"]:
        draft = create_notice(client, admin, audience=audience, audience_value=[last])
        reads = []

        def count(conn, cursor, stmt, *args, reads=reads):
            if stmt.lstrip().upper().startswith("SELECT"):
                reads.append(stmt)

        event.listen(engine, "before_cursor_execute", count)
        try:
            result = publish(client, admin, draft["id"])
        finally:
            event.remove(engine, "before_cursor_execute", count)
        counts.append(len(reads))
        expected = 1 if audience == "user" else 10001
        assert result["notified_users"] == expected
        stats = client.get(f"{ROOT}/{draft['id']}/stats", headers=admin).json()["data"]
        assert stats["target_users"] == stats["delivered_users"] == expected
        with client.app.state.session_factory() as db:
            assert db.query(Message).filter_by(notice_id=draft["id"], user_id=last).count() == 1
    assert counts[1] <= counts[0]

    # A member matching only beyond the old first 10,000 rows must still be counted.
    with client.app.state.session_factory() as db:
        db.get(User, last).vip_permanent = True
        db.commit()
    segment = client.post(
        "/api/v1/admin/segments",
        headers=admin,
        json={"name": "合成会员", "code": "notice_qa", "rules": {"vip": "active"}},
    )
    assert segment.status_code == 200
    members = client.get(
        f"/api/v1/admin/segments/{segment.json()['data']['id']}/members", headers=admin
    ).json()["data"]
    assert members["total"] == 1 and members["items"][0]["id"] == last
    draft = create_notice(client, admin, audience="segment", audience_value=["notice_qa"])
    assert publish(client, admin, draft["id"])["notified_users"] == 1
    with client.app.state.session_factory() as db:
        assert db.scalar(select(Message.user_id).where(Message.notice_id == draft["id"])) == last


def test_segment_feed_loads_only_the_logged_in_member(client):
    admin = headers(client)
    uid, auth = recipient(client, admin, "reader")
    _, other = recipient(client, admin, "outside")
    with client.app.state.session_factory() as db:
        db.get(User, uid).vip_permanent = True
        db.commit()
    created = client.post(
        "/api/v1/admin/segments",
        headers=admin,
        json={"name": "仅会员", "code": "read_vip", "rules": {"vip": "active"}},
    )
    assert created.status_code == 200
    for _ in range(3):
        draft = create_notice(client, admin, audience="segment", audience_value=["read_vip"])
        assert publish(client, admin, draft["id"])["notified_users"] == 1
    loaded = []

    def record(user, context):
        loaded.append(user.id)

    event.listen(User, "load", record)
    try:
        feed = client.get(ACTIVE, headers=auth).json()["data"]
    finally:
        event.remove(User, "load", record)
    assert len(feed) == 3 and all(row["audience_value"] == [] for row in feed)
    assert set(loaded) == {uid}
    assert client.get(ACTIVE, headers=other).json()["data"] == []


def test_notice_segment_audit_failure_cannot_change_recipient_rules(client, monkeypatch):
    from app.models import UserSegment
    from app.modules.operations.routes import segments

    admin = headers(client)
    root = "/api/v1/admin/segments"
    body = {"code": "audit_target", "name": "会员定向", "rules": {"vip": "active"}}
    result = client.post(root, headers=admin, json=body)
    assert result.status_code == 200
    segment_id = result.json()["data"]["id"]
    path = f"{root}/{segment_id}"

    def fail(*args, **kwargs):
        raise RuntimeError("segment audit unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(segments, "audit", fail)
        with pytest.raises(RuntimeError, match="segment audit unavailable"):
            client.patch(path, headers=admin, json={"rules": {"vip": "never"}})
    with client.app.state.session_factory() as db:
        assert db.get(UserSegment, segment_id).rules == body["rules"]
    assert client.patch(path, headers=admin, json={"name": "会员公告"}).status_code == 200
    assert client.delete(path, headers=admin).status_code == 200
    with client.app.state.session_factory() as db:
        actions = db.scalars(
            select(Audit.action).where(Audit.action.like("admin.segment.%")).order_by(Audit.id)
        ).all()
        assert actions == ["admin.segment.create", "admin.segment.update", "admin.segment.disable"]
