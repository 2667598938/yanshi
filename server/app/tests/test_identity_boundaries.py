"""渠道账号内部标识、恢复权益和多房共享的交叉回归。"""

from datetime import timedelta

from app.models import CommerceOrder, LearningRecord, User, UserAuth
from app.models.ai import AIWalletBucket
from app.modules.ai.services import ai_agent, ai_wallet
from app.tests.test_channel_consent import CONFIRM, phone, unregistered
from app.tests.test_commerce import _make_paid_sandbox_membership
from app.tests.test_group_v1 import headers, push
from app.tests.test_owner_recovery import RESET, issue, setup
from app.tests.test_room_grants import BASE, grant, items, pair
from app.tests.test_room_sharing import join, room
from app.time import utcnow


def test_internal_key_never_appears_in_admin_export(client):
    payload = unregistered(client, phone(client), "phone")
    uid = client.post(CONFIRM, json=payload).json()["data"]["user_id"]
    admin = headers(client)
    export = client.get("/api/v1/admin/export", headers=admin)
    assert export.is_success
    assert "external:" not in export.text
    assert next(u for u in export.json()["data"]["users"] if u["id"] == uid)["email"] == ""
    assert "external:" not in client.get("/api/v1/admin/members", headers=admin).text


def test_recovery_preserves_study_order_binding_and_balance(client):
    buyer, owner, request = setup(client)
    uid = request["user_id"]
    admin = headers(client)
    push(client, buyer, [{"id": "kept", "type": "task", "title": "原始任务"}])
    assert client.put(
        "/api/v1/admin/commerce/config", headers=admin, json={"payment_mode": "sandbox"}
    ).is_success
    _make_paid_sandbox_membership(client, admin, buyer, "preserved-recovery")
    factory = client.app.state.session_factory
    with factory.begin() as db:
        ai_wallet.grant(db, uid, 1, "synthetic", 100, utcnow() + timedelta(days=5))
    with factory.begin() as db:
        db.add(UserAuth(user_id=uid, provider="qq", provider_uid="synthetic"))

    def snapshot():
        with factory() as db:
            order = db.query(CommerceOrder).filter_by(user_id=uid).one()
            return (
                db.get(User, uid).vip_until,
                order.order_no,
                order.status,
                order.refunded_cents,
                db.get(LearningRecord, (uid, "kept")).body,
                db.query(UserAuth).filter_by(user_id=uid).one().provider_uid,
                [
                    (r.grant_key, r.reserved, r.available)
                    for r in db.query(AIWalletBucket)
                    .filter_by(user_id=uid)
                    .order_by(AIWalletBucket.id)
                ],
            )

    original = snapshot()
    _, body = issue(client, owner, request)
    assert client.post(RESET, json=body).is_success
    assert client.get("/api/v1/auth/me", headers=buyer).status_code == 401
    assert snapshot() == original


def test_shared_task_never_becomes_personal_context_or_export(client):
    admin, other, first = pair(client)
    second = room(client, admin, "第二房间")
    join(client, other, second)
    title = "隔离共享标记"
    for r in (first, second):
        grant(client, admin, r["id"], ["task_title"])
    push(client, admin, [{"id": "private", "type": "task", "title": title}])
    uid = client.get("/api/v1/auth/me", headers=other).json()["data"]["id"]
    for i in range(3):
        if i:
            grant(client, admin, (first if i == 1 else second)["id"], [])
        assert (title in str(items(client, other))) == (i < 2)
        with client.app.state.session_factory() as db:
            assert title not in str(ai_agent.my_data(db, uid, [], 50))
        for url, h in [("/api/v1/admin/export", admin), ("/api/v1/sync/records", other)]:
            res = client.get(url, headers=h)
            assert res.is_success and title not in res.text
    assert title not in str(items(client, other, BASE + "/changes"))
