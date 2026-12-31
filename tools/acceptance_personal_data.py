"""Synthetic T36/T73/T75/T88 API checks. Run explicitly from server with pytest."""

import json
from contextlib import closing
from uuid import uuid4

import pytest
from app.models import Audit
from app.tests.conftest import login
from app.tests.test_beta_end_to_end import actors, h
from app.tests.test_group_v1 import push
from fastapi.testclient import TestClient
from sqlalchemy import select

pytest_plugins = ["app.tests.conftest"]


def read(client, headers, path):
    response = client.get(path, headers=headers)
    assert response.status_code == 200
    return response.json()["data"]


@pytest.fixture
def accounts(client):
    config = client.app.state.settings
    assert config.environment == "test" and not config.commerce_online_enabled
    admin, owner, uid = actors(client)
    with closing(TestClient(client.app)) as second:
        peer = h(login(second, "beta-owner@test.com", "Friend2028")["access_token"])
        yield admin, owner, uid, second, peer


def test_school_edit_sort_and_empty_list_survive_second_login(client, accounts):
    other, owner, _, second, peer = accounts
    url = "/api/v1/schools"
    initial = read(client, other, url)
    for index in range(9):
        body = {
            "key": f"school-{index}",
            "name": f"示例{index}",
            "sort_order": 100 + index,
        }
        assert client.post(url, headers=owner, json=body).status_code == 200
    changes = {"name": "改名测试", "info": {"intro": "合成简介"}, "sort_order": -99}
    path = url + "/school-8"
    assert client.put(path, headers=owner, json=changes).status_code == 200
    rows = read(second, peer, url)
    assert rows[0]["key"] == "school-8"
    assert all(rows[0][key] == value for key, value in changes.items())
    assert client.get(path, headers=other).status_code == 404
    for row in rows:
        assert client.delete(url + "/" + row["key"], headers=owner).status_code == 200
    assert read(second, peer, url) == read(client, owner, url) == []
    assert read(client, other, url) == initial


def test_time_nodes_sync_and_delete_without_resetting_other_account(client, accounts):
    other, owner, _, second, peer = accounts
    url = "/api/v1/time-nodes"
    original = read(client, other, url)

    def send(handle, headers, rows, change=None):
        edits = []
        for row in rows:
            edits.append(
                {"id": row["id"], "expectedRevision": row["_rev"], "record": change}
            )
        response = handle.post(
            "/api/v1/sync/commands",
            headers=headers,
            json={"operationId": str(uuid4()), "changes": edits},
        )
        assert response.status_code == 200

    records = [
        {
            "id": f"node-{i}",
            "type": "timeNode",
            "value": {
                "node_name": name,
                "target_date": f"2028-0{i + 1}-01",
                "show_on_home": i != 1,
                "custom_msg": f"寄语{i}",
            },
        }
        for i, name in enumerate(("初试", "出分", "复试"))
    ]
    push(client, owner, records)
    nodes = {r["id"]: r for r in read(second, peer, url)}
    for record in records:
        assert all(nodes[record["id"]][k] == v for k, v in record["value"].items())
    edited = records[1]
    edited["value"].update(
        show_on_home=True, custom_msg="换一条", target_date="2028-02-29"
    )
    send(second, peer, [nodes[edited["id"]]], edited)
    final = read(client, owner, url)
    changed = next(r for r in final if r["id"] == edited["id"])
    assert all(changed[k] == v for k, v in edited["value"].items())
    send(client, owner, final)
    assert read(second, peer, url) == read(client, owner, url) == []
    assert read(client, other, url) == original


def test_admin_reason_audit_and_notification(client, accounts):
    admin, owner, uid, _, _ = accounts
    url = f"/api/v1/admin/members/{uid}"
    assert client.delete(url, headers=admin).status_code == 403
    for field, value in (("daily_goal_min", 999), ("target_school", "无权改写")):
        assert client.put(url, headers=admin, json={field: value}).status_code == 403

    def notices():
        return [
            r["id"]
            for r in read(client, owner, "/api/v1/messages")
            if r["kind"] == "vip"
        ]

    before = notices()
    payload = {"vip_action": "grant", "vip_days": 5, "note": "短备注"}
    assert client.put(url, headers=admin, json=payload).status_code == 400
    assert notices() == before
    payload["note"] = "合成权限测试备注"
    assert client.put(url, headers=admin, json=payload).status_code == 200
    assert len(set(notices()) - set(before)) == 1
    with client.app.state.session_factory() as db:
        log = db.scalars(
            select(Audit).where(
                Audit.action == "admin.update_member", Audit.user_id == uid
            )
        ).one()
        assert log.actor_id == read(client, admin, "/api/v1/auth/me")["id"]
        detail = json.loads(log.detail)
        assert detail["before"]["vip_until"] is None
        assert detail["after"]["vip_until"]
        assert all(detail["changes"][k] == v for k, v in payload.items())
