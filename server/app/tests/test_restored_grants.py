"""合成数据，临时 SQLite 和隔离恢复目标。"""

from fastapi.testclient import TestClient

from app.config import WorkspaceOperator
from app.main import create_app
from app.models.account import VipAdjustmentReceipt
from app.tests.conftest import workspace_fixture, workspace_proof
from app.tests.test_group_v1 import push
from app.tests.test_room_grants import BASE, grant, items, pair
from app.tests.test_room_sharing import circle_login, join
from app.tests.test_study_recovery import restored_settings
from app.tests.test_sync import ADMIN
from app.tests.test_vip_retry import RENEW, counts, setup_member


def test_recovery_preserves_revocation_and_membership_receipt(client, tmp_path):
    assert client.app.state.settings.is_sqlite
    a, b, room = pair(client)
    rid = room["id"]
    push(client, a, [{"id": "before", "type": "task", "title": "历史"}])
    revision = grant(client, a, rid, ["task_title"])["revision"]
    push(client, a, [{"id": "after", "type": "task", "title": "后续"}])
    assert [r["id"] for r in items(client, b)] == ["after"]
    revoked = grant(client, a, rid, [])
    uid, path, admin, _ = setup_member(client)
    purchase = client.put(path, headers=admin, json=RENEW)
    assert purchase.status_code == 200
    with restored_settings(client.app.state.settings, tmp_path) as settings:
        api = create_app(settings)
        try:
            assert api.state.engine.url.database != client.app.state.engine.url.database
            with TestClient(api) as other:
                # 隔离副本不得接受原实例的任何访问令牌。两名成员重新登录。
                for expired in (a, b, admin):
                    assert other.get(BASE, headers=expired).status_code == 401
                assert other.put(path, headers=admin, json=RENEW).status_code == 401
                session = other.post("/api/v1/auth/login", json=ADMIN)
                assert session.is_success
                token = session.json()["data"]["access_token"]
                fresh = {"Authorization": "Bearer " + token}
                viewer = circle_login(other, 1)
                assert len(items(other, fresh)) == 2
                for endpoint in (BASE, BASE + "/changes"):
                    assert other.get(endpoint, headers=viewer).status_code == 404
                sharing = f"/api/v1/rooms/{rid}/sharing"
                restored = other.get(sharing, headers=fresh).json()["data"]
                assert restored["revision"] not in (revision, revoked["revision"])
                assert restored["fields"] == revoked["fields"] == []
                assert restored["mistakes"] == [] and restored["granted_at"] is None
                stale = {"revision": revision, "fields": ["task_title"], "confirmed": True}
                assert other.put(sharing, headers=fresh, json=stale).status_code == 403
                assert other.post(
                    sharing + "/confirm", headers=fresh, json={"accept_sharing": True}
                ).is_success
                assert other.put(sharing, headers=fresh, json=stale).status_code == 409
                join(other, viewer, room)
                assert other.get(BASE, headers=viewer).status_code == 404
                assert other.put(
                    "/api/v1/users/me", headers=fresh, json={"is_private_mode": False}
                ).is_success
                assert items(other, viewer) == items(other, viewer, BASE + "/changes") == []
                # 会员回执可回放，但必须先在测试副本重新配置并通过独立 MFA。
                admin = admin | fresh
                assert other.put(path, headers=admin, json=RENEW).status_code == 403
                config = api.state.settings
                assert config.workspace_operators == []
                seed = workspace_fixture(config)
                config.workspace_operators = [
                    WorkspaceOperator(
                        admin_id=session.json()["data"]["user"]["id"],
                        subject=config.workspace_subject,
                        password_hash=config.workspace_password_hash,
                        totp_secret=config.workspace_totp_secret,
                        access="full",
                    )
                ]
                for _ in range(2):
                    mfa = other.post(
                        "/api/v1/owner/workspace-session", headers=fresh, json=workspace_proof(seed)
                    )
                    if mfa.is_success:
                        break
                assert mfa.is_success
                retry = other.put(path, headers=admin, json=RENEW)
                assert retry.status_code == 200 and retry.json()["data"]["replayed"]
                assert retry.json()["data"]["vip_until"] == purchase.json()["data"]["vip_until"]
                assert counts(other, uid) == (1, 1, 1)
                with api.state.session_factory() as db:
                    assert db.query(VipAdjustmentReceipt).count() == 1
        finally:
            api.state.engine.dispose()
