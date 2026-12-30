from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, timedelta

from app.models import Message, SupportShift, SupportTicket, User
from app.models.support import SupportAlert
from app.services.support_schedule import notify_due
from app.tests.test_commerce import h, login, member
from app.time import utcnow


def test_roster_dispatch_and_conflicts(client):
    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    mh = h(member(client, ah)["access_token"])
    settings = client.app.state.settings
    settings.support_auto_dispatch = True
    with client.app.state.session_factory() as db:
        agent = User(
            email="agent@example.test", nickname="值班客服", role="admin", password_hash="unused"
        )
        db.add(agent)
        db.commit()
        agent_id = agent.id
        member_id = db.query(User).filter_by(role="member").first().id
    path = "/api/v1/admin/support/schedules"
    now = utcnow().replace(tzinfo=UTC)

    def book(left, right, headers=ah, aid=agent_id):
        return client.post(
            path,
            headers=headers,
            json=dict(admin_id=aid, starts_at=left.isoformat(), ends_at=right.isoformat()),
        )

    start, end = now - timedelta(minutes=10), now + timedelta(hours=1)
    assert book(start, end, mh).status_code == 403
    assert book(start, end, aid=member_id).status_code == 404
    assert book(end, start).status_code == 400
    assert book(start.replace(tzinfo=None), end).status_code in (400, 422)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: book(start, end), range(2)))
    assert sorted(r.status_code for r in results) == [200, 409]
    row = next(r.json()["data"] for r in results if r.status_code == 200)
    assert row["on_duty"] and row["starts_at"].endswith("Z")
    assert book(end, end + timedelta(hours=1)).status_code == 200
    active = client.get(path, headers=ah, params={"start": str(start.date())}).json()["data"]
    assert len(active["items"]) == 2

    def ticket():
        return client.post(
            "/api/v1/support/tickets",
            headers=mh,
            json=dict(subject="排班派单", description="测试自动派单"),
        ).json()["data"]

    assert ticket()["assignee_id"] == agent_id
    url = f"{path}/{row['id']}"
    assert client.delete(url, headers=mh).status_code == 403
    assert client.delete(url, headers=ah).status_code == 200
    assert client.delete(url, headers=ah).status_code == 409
    assert ticket()["assignee_id"] != agent_id
    with client.app.state.session_factory() as db:
        assert db.query(SupportShift).count() == 0


def test_reminders_and_escalation(client):
    sessions = client.app.state.session_factory
    cfg = client.app.state.settings
    cfg.support_first_response_minutes = 30
    cfg.support_resolution_minutes = 60
    start = utcnow()
    with sessions() as db:
        uid = db.query(User).filter_by(role="admin").first().id
        for i in range(3):
            db.add(
                SupportTicket(
                    ticket_no="TEST" + str(i),
                    user_id=uid,
                    subject="私密标题",
                    description="私密内容",
                    created_at=start,
                    status="resolved" if i == 1 else "open",
                    assignee_id=uid,
                    first_response_at=start if i == 2 else None,
                )
            )
        db.commit()

    def run(minutes):
        return notify_due(sessions, cfg, start + timedelta(minutes=minutes))

    cfg.support_sla_alerts = False
    assert not run(28)
    cfg.support_sla_alerts = True
    assert not run(23)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(run, [25, 25])) == [0, 1]
    assert not run(30)
    assert run(31) == 1
    with sessions() as db:
        assert db.query(SupportTicket).filter_by(priority="high").one().ticket_no == "TEST0"
    assert run(55) == 2 and run(61) == 2 and run(62) == 0
    with sessions() as db:
        assert db.query(SupportAlert).count() == 6
        items = db.query(Message).filter_by(kind="support").all()
        assert len(items) == 6
        assert all(
            m.user_id == uid and "私密" not in m.content and m.link == "/admin/support"
            for m in items
        )
