from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from sqlalchemy import select

from app.models import Audit, EmailJob, User
from app.services import commerce_checks, maintenance, support_schedule
from app.services.messages import create_message
from app.tests.test_entitlements_jobs import setup_user
from app.time import utcnow

ROOT = "/api/v1/admin/operation-policy"


def test_admin_policy_versions_and_existing_ticket(client):
    admin, _, member = setup_user(client)
    sessions = client.app.state.session_factory
    settings = client.app.state.settings
    assert client.get(ROOT, headers=member).status_code == 403
    view = client.get(ROOT, headers=admin).json()["data"]
    assert not view["checks_enabled"] and view["revision"] == 0
    body = dict(
        expected_revision=0,
        reason="节假日排班",
        values=dict(view["values"], first_minutes=10, resolution_minutes=20, auto_dispatch=True),
    )
    assert client.put(ROOT, headers=member, json=body).status_code == 403
    for changes in [
        {"first_minutes": 21},
        {"resolution_minutes": 0},
        {"alerts": "false"},
        {"commerce_online_enabled": True},
    ]:
        assert (
            client.put(
                ROOT, headers=admin, json={**body, "values": {**body["values"], **changes}}
            ).status_code
            == 400
        )

    def save(_):
        return client.put(ROOT, headers=admin, json=body).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(save, range(2))) == [200, 409]
    url = "/api/v1/support/tickets"

    def create():
        return client.post(
            url, headers=member, json={"subject": "工单测试", "description": "能否修改考试日期"}
        ).json()["data"]

    first = create()
    assert first["assignee_id"] and first["sla"]["first_response_limit_minutes"] == 10
    body.update(expected_revision=1, values=view["defaults"])
    assert save(0) == 200
    assert create()["sla"]["first_response_limit_minutes"] == 30
    assert (
        client.get(url + "/" + first["ticket_no"], headers=member).json()["data"]["sla"][
            "resolution_limit_minutes"
        ]
        == 20
    )
    assert support_schedule.notify_due(sessions, settings, utcnow() + timedelta(minutes=11)) == 1
    with sessions() as db:
        assert (
            len(db.scalars(select(Audit).where(Audit.action == "admin.operation_policy")).all())
            == 2
        )


def test_paused_workers_and_recipient_revalidation(client, monkeypatch):
    admin, member, _ = setup_user(client)
    sessions = client.app.state.session_factory
    settings = client.app.state.settings
    recipients = []
    monkeypatch.setattr(maintenance, "deliver", lambda s, email, *args: recipients.append(email))
    with sessions() as db:
        user = db.get(User, member["id"])
        for n in range(3):
            create_message(db, user, "system", str(n), "通知", email=True, settings=settings)
        db.commit()
        jobs = db.scalars(select(EmailJob).order_by(EmailJob.id)).all()
        jobs[0].recipient = "old@test.com"
        cancel = f"/api/v1/admin/email-jobs/{jobs[1].id}/cancel"
        db.commit()

    def save(**changes):
        current = client.get(ROOT, headers=admin).json()["data"]
        result = client.put(
            ROOT,
            headers=admin,
            json=dict(
                expected_revision=current["revision"],
                values={**current["values"], **changes},
                reason="暂停通知",
            ),
        )
        assert result.status_code == 200, result.text

    calls = []

    def run(*args):
        calls.append(args[-1])
        return 1

    monkeypatch.setattr(commerce_checks, "reconcile", run)
    settings.commerce_reconciliation_enabled = True
    save(mail_paused=True, checks_paused=True)
    maintenance.deliver_email_jobs(sessions, settings)
    commerce_checks.daily(sessions, settings)
    assert not recipients and not calls
    assert client.post(cancel, headers=admin).status_code == 200
    assert client.post(cancel, headers=admin).status_code == 409
    save(mail_paused=False, mail_batch=1, checks_paused=False, check_days=2, check_batch=3)
    maintenance.deliver_email_jobs(sessions, settings)
    assert not recipients
    maintenance.deliver_email_jobs(sessions, settings)
    assert recipients == ["entitlement@test.com"]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: commerce_checks.daily(sessions, settings), range(2)))
    assert calls == [3, 2]
