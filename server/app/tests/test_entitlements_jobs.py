from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from sqlalchemy import select

from app.infra.services.maintenance import deliver_email_jobs, enqueue_expiry_notifications
from app.models import EmailJob, FeatureRequest, Message, User
from app.modules.notifications.services.messages import create_message
from app.modules.operations.services.features import is_vip
from app.tests.conftest import login
from app.tests.test_rooms import ADMIN, h, make_member
from app.time import utcnow


def setup_user(client):
    owner = h(login(client, **ADMIN)["access_token"])
    member = make_member(client, owner, "entitlement@test.com", "权益同学")
    return owner, member, h(login(client, "entitlement@test.com", "Friend2028")["access_token"])


def test_permanent_no_longer_issued_and_explicit_expiry_vip(client):
    owner, member, headers = setup_user(client)
    url = f"/api/v1/admin/members/{member['id']}"
    # P5：永久 VIP 已停售，管理员入口明确拒绝，不再新发永久。
    result = client.put(
        url, headers=owner, json={"vip_action": "permanent", "note": "开通永久会员权益"}
    )
    assert result.status_code == 400 and "永久" in result.text
    # 历史永久（P5 前发放）仍有效，但标记为待确认的 legacy；指定到期即转期。
    from app.models import User as _User

    with client.app.state.session_factory() as db:
        db.get(_User, member["id"]).vip_permanent = True
        db.commit()
    status = client.get("/api/v1/vip/status", headers=headers).json()["data"]
    assert status["is_vip"] and status["legacy_permanent"] and status["needs_confirmation"]
    end = utcnow() + timedelta(days=5)
    result = client.put(
        url,
        headers=owner,
        json={
            "vip_action": "set_expiry",
            "vip_until": end.isoformat() + "Z",
            "note": "调整到期时间测试",
        },
    )
    assert result.status_code == 200 and result.json()["data"]["vip_permanent"] is False
    assert client.get("/api/v1/vip/status", headers=headers).json()["data"]["is_vip"]
    assert (
        client.put(
            url, headers=owner, json={"vip_action": "set_expiry", "note": "缺少日期需要拒绝"}
        ).status_code
        == 400
    )


def test_same_code_race_only_one_user_can_redeem(client):
    owner, _member, first = setup_user(client)
    make_member(client, owner, "entitlement2@test.com", "权益乙")
    second = h(login(client, "entitlement2@test.com", "Friend2028")["access_token"])
    code = client.post("/api/v1/admin/invites", headers=owner, json={"vip_days": 30}).json()[
        "data"
    ]["code"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(
            pool.map(
                lambda headers: (
                    client.post(
                        "/api/v1/vip/redeem", headers=headers, json={"code": code}
                    ).status_code
                ),
                [first, second],
            )
        )
    assert sorted(statuses) == [200, 400]
    assert (
        sum(
            client.get("/api/v1/vip/status", headers=headers).json()["data"]["is_vip"]
            for headers in [first, second]
        )
        == 1
    )


def test_two_codes_same_user_extend_without_lost_update(client):
    owner, _member, headers = setup_user(client)
    codes = [
        client.post("/api/v1/admin/invites", headers=owner, json={"vip_days": 30}).json()["data"][
            "code"
        ]
        for _ in range(2)
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda code: (
                    client.post(
                        "/api/v1/vip/redeem", headers=headers, json={"code": code}
                    ).status_code
                ),
                codes,
            )
        )
    assert results == [200, 200]
    assert client.get("/api/v1/vip/status", headers=headers).json()["data"]["days_left"] >= 60


def test_email_jobs_are_transactional_retryable_and_admin_visible(client, monkeypatch):
    owner, member, _headers = setup_user(client)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    with factory() as db:
        user = db.get(User, member["id"])
        create_message(db, user, "system", "回滚邮件", "不能发送", email=True, settings=settings)
        db.rollback()
    with factory() as db:
        assert db.scalar(select(EmailJob)) is None
        user = db.get(User, member["id"])
        create_message(db, user, "system", "测试重试", "可重试通知", email=True, settings=settings)
        db.commit()

    def fail(*args):
        raise RuntimeError("smtp down")

    monkeypatch.setattr("app.infra.services.maintenance.deliver", fail)
    deliver_email_jobs(factory, settings)
    with factory() as db:
        job = db.scalar(select(EmailJob))
        assert job.status == "retry" and job.attempts == 1 and job.sent_at is None
        job.status, job.attempts = "failed", 5
        job_id = job.id
        db.commit()
    assert client.post(f"/api/v1/admin/email-jobs/{job_id}/retry", headers=owner).status_code == 200
    sent = []
    monkeypatch.setattr(
        "app.infra.services.maintenance.deliver", lambda *args: sent.append(args[1])
    )
    deliver_email_jobs(factory, settings)
    assert sent == ["entitlement@test.com"]
    assert (
        client.get("/api/v1/admin/email-jobs?status=sent", headers=owner).json()["data"][0][
            "status"
        ]
        == "sent"
    )
    assert client.post(f"/api/v1/admin/email-jobs/{job_id}/retry", headers=owner).status_code == 409


def test_expiry_notice_once_and_vip_auto_approval_expires(client):
    owner, member, headers = setup_user(client)
    client.put(
        f"/api/v1/admin/members/{member['id']}",
        headers=owner,
        json={"vip_action": "grant", "vip_days": 1, "note": "到期任务验证会员"},
    )
    result = client.post(
        "/api/v1/requests", headers=headers, json={"feature": "ai", "reason": "开通自动审批功能"}
    )
    assert result.status_code == 200 and result.json()["data"]["status"] == "approved"
    with client.app.state.session_factory() as db:
        user = db.get(User, member["id"])
        user.vip_until = utcnow() - timedelta(seconds=1)
        db.commit()
        assert not is_vip(user)
    for _ in range(2):
        enqueue_expiry_notifications(client.app.state.session_factory, client.app.state.settings)
    with client.app.state.session_factory() as db:
        notices = db.scalars(select(Message).where(Message.title == "VIP 已到期")).all()
        assert len(notices) == 1
        request = db.get(FeatureRequest, result.json()["data"]["id"])
        assert request.status == "revoked" and request.active_key is None
    assert (
        client.post(
            "/api/v1/requests",
            headers=headers,
            json={"feature": "ai", "reason": "到期后重新申请授权"},
        ).status_code
        == 200
    )


def test_rejection_requires_reason_and_concurrent_review_only_once(client):
    owner, _member, headers = setup_user(client)
    rid = client.post(
        "/api/v1/requests", headers=headers, json={"feature": "ai", "reason": "需要使用学习助教"}
    ).json()["data"]["id"]
    url = f"/api/v1/admin/requests/{rid}/review"
    assert (
        client.post(url, headers=owner, json={"action": "reject", "note": "太短"}).status_code
        == 400
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: (
                    client.post(
                        url, headers=owner, json={"action": "approve", "note": ""}
                    ).status_code
                ),
                [1, 2],
            )
        )
    assert sorted(results) == [200, 400]


def test_slow_mail_batch_does_not_expire_a_new_claim(client, monkeypatch):
    from app.infra.services import maintenance

    factory, settings = client.app.state.session_factory, client.app.state.settings
    with factory.begin() as db:
        user = db.get(User, 1)
        for title in ("先领取", "后领取"):
            create_message(db, user, "system", title, title, email=True, settings=settings)

    now = utcnow()
    sent = []

    def send(_settings, _recipient, _subject, content):
        nonlocal now
        sent.append(content)
        if content == "先领取":
            # Simulate cumulative processing time earlier in the batch.
            now += timedelta(minutes=4)
        elif len(sent) == 2:
            # A second worker checks for abandoned sends during this fresh delivery.
            maintenance.deliver_email_jobs(factory, settings)

    monkeypatch.setattr(maintenance, "utcnow", lambda: now)
    monkeypatch.setattr(maintenance, "deliver", send)
    maintenance.deliver_email_jobs(factory, settings)
    assert sent == ["先领取", "后领取"]
    with factory() as db:
        jobs = db.scalars(select(EmailJob).order_by(EmailJob.id)).all()
        assert [(job.status, job.attempts) for job in jobs] == [("sent", 1), ("sent", 1)]


def test_manual_retry_cannot_steal_worker_lease(client, monkeypatch):
    owner, member, _ = setup_user(client)
    factory = client.app.state.session_factory
    with factory() as db:
        user = db.get(User, member["id"])
        create_message(
            db, user, "system", "合成通知", "并发领取", email=True, settings=client.app.state.settings
        )
        db.flush()
        job = db.scalar(select(EmailJob))
        job.status = "retry"
        job_id = job.id
        db.commit()

    session_type = factory.class_
    original = session_type.get
    claimed = False

    def claim_after_read(self, model, key, *args, **kwargs):
        nonlocal claimed
        row = original(self, model, key, *args, **kwargs)
        if model is EmailJob and key == job_id and not claimed:
            claimed = True
            with factory() as worker:
                task = worker.get(EmailJob, job_id)
                task.status = "sending"
                task.lease_token = "worker-holds-lease"
                task.locked_at = utcnow()
                worker.commit()
        return row

    monkeypatch.setattr(session_type, "get", claim_after_read)
    response = client.post(f"/api/v1/admin/email-jobs/{job_id}/retry", headers=owner)
    assert claimed
    assert response.status_code == 409
    with factory() as db:
        task = db.get(EmailJob, job_id)
        assert (task.status, task.lease_token) == ("sending", "worker-holds-lease")


def test_mail_claim_rechecks_recipient_and_active_account(client, monkeypatch):
    from app.infra.services import maintenance

    factory, settings = client.app.state.session_factory, client.app.state.settings
    sent = []
    monkeypatch.setattr(maintenance, "deliver", lambda *args: sent.append(args[1]))
    with factory.begin() as db:
        user = db.get(User, 1)
        create_message(db, user, "system", "旧收件人", "不能转发", email=True, settings=settings)
        user.email = "replaced@example.invalid"
    maintenance.deliver_email_jobs(factory, settings)
    with factory.begin() as db:
        user = db.get(User, 1)
        create_message(db, user, "system", "停用前", "不能发送", email=True, settings=settings)
        user.status = "banned"
    maintenance.deliver_email_jobs(factory, settings)
    assert sent == []
    with factory() as db:
        jobs = db.scalars(select(EmailJob)).all()
        assert len(jobs) == 2
        assert all(j.status == "cancelled" and not j.lease_token and not j.locked_at for j in jobs)
