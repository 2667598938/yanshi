"""合成数据，临时 SQLite 和隔离恢复目标。"""

from fastapi.testclient import TestClient

from app.main import create_app
from app.models.account import VipAdjustmentReceipt
from app.tests.conftest import open_test_workspace
from app.tests.test_group_v1 import push
from app.tests.test_room_grants import BASE, grant, items, pair
from app.tests.test_study_recovery import restored_settings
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
                assert len(items(other, a)) == 2
                assert items(other, b) == items(other, b, BASE + "/changes") == []
                sharing = f"/api/v1/rooms/{rid}/sharing"
                assert other.get(sharing, headers=a).json()["data"] == revoked
                stale = {"revision": revision, "fields": ["task_title"], "confirmed": True}
                assert other.put(sharing, headers=a, json=stale).status_code == 409
                assert items(other, b) == []
                assert other.put(path, headers=admin, json=RENEW).status_code == 403
                open_test_workspace(other, admin["Authorization"].split()[1])
                retry = other.put(path, headers=admin, json=RENEW)
                assert retry.status_code == 200 and retry.json()["data"]["replayed"]
                assert retry.json()["data"]["vip_until"] == purchase.json()["data"]["vip_until"]
                assert counts(other, uid) == (1, 1, 1)
                with api.state.session_factory() as db:
                    assert db.query(VipAdjustmentReceipt).count() == 1
        finally:
            api.state.engine.dispose()
