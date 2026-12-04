from app.models import EmailJob, FeatureRequest, Inspiration, Message, Resource
from app.tests.conftest import login
from app.tests.test_rooms import make_member
from app.time import utcnow


def headers(client):
    return {"Authorization": "Bearer " + login(client, "admin@test.com", "Admin2028")["access_token"]}


def test_work_queue_uses_real_pending_facts_and_records_processing(client):
    admin = headers(client)
    member = make_member(client, admin, "queue@example.invalid", "待办合成账号")
    uid = member["id"]
    with client.app.state.session_factory() as db:
        db.add(FeatureRequest(user_id=uid, feature="resource", reason="synthetic", status="pending"))
        db.add(FeatureRequest(user_id=uid, feature="text_room", reason="synthetic", status="rejected"))
        db.add(Inspiration(user_id=uid, content="合成投稿", status="pending"))
        db.add(Inspiration(user_id=uid, content="已审核的合成投稿", status="approved"))
        db.add(Resource(user_id=uid, title="合成资料", url="https://example.invalid/resource", review_status="pending"))
        db.add(Resource(user_id=uid, title="已删除的合成资料", url="https://example.invalid/deleted", review_status="pending", deleted_at=utcnow()))
        message = Message(user_id=uid, kind="system", title="合成通知", content="synthetic")
        db.add(message); db.flush()
        job = EmailJob(user_id=uid, message_id=message.id, recipient="queue@example.invalid", subject="合成通知", content="synthetic", status="failed")
        db.add(job); db.commit(); job_id = job.id
        retry_message = Message(user_id=uid, kind="system", title="自动重试通知", content="synthetic")
        db.add(retry_message); db.flush()
        db.add(EmailJob(user_id=uid, message_id=retry_message.id, recipient="queue@example.invalid", subject="自动重试通知", content="synthetic", status="retry"))
        db.commit()
    before = client.get("/api/v1/admin/work-queue", headers=admin)
    assert before.status_code == 200
    data = before.json()["data"]
    assert {row["key"]: row["count"] for row in data["queues"]} == {"requests": 1, "inspirations": 1, "resources": 1, "failed_emails": 1}
    assert all(row["oldest_at"] for row in data["queues"])
    assert "synthetic" not in before.text and "queue@example.invalid" not in before.text
    assert client.post(f"/api/v1/admin/email-jobs/{job_id}/retry", headers=admin).json()["data"] == {"queued": True}
    after = client.get("/api/v1/admin/work-queue", headers=admin).json()["data"]
    assert next(row for row in after["queues"] if row["key"] == "failed_emails")["count"] == 0
    receipt = after["recent_actions"][0]
    assert receipt["action"] == "email.retry"
    record = client.get("/api/v1/admin/audit-logs", params={"audit_id": receipt["id"]}, headers=admin).json()["data"]
    assert len(record) == 1 and record[0]["id"] == receipt["id"]
    assert client.get("/api/v1/admin/audit-logs", params={"audit_id": -1}, headers=admin).status_code == 400
    assert client.get("/api/v1/admin/audit-logs", params={"audit_id": 2 ** 63}, headers=admin).status_code == 400


def test_work_queue_denies_anonymous_and_member_and_empty_is_real_zero(client):
    assert client.get("/api/v1/admin/work-queue").status_code == 401
    admin = headers(client)
    make_member(client, admin, "ordinary@example.invalid", "普通合成账号")
    member = {"Authorization": "Bearer " + login(client, "ordinary@example.invalid", "Friend2028")["access_token"]}
    assert client.get("/api/v1/admin/work-queue", headers=member).status_code == 403
    data = client.get("/api/v1/admin/work-queue", headers=admin).json()["data"]
    assert all(row["count"] == 0 and row["oldest_at"] is None for row in data["queues"])
    assert data["recent_actions"] == []
