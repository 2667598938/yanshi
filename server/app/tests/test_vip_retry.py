"""管理员发放权益的回执必须和权益、消息、发件队列及审计同成同败。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.models import Audit, EmailJob, Message, User
from app.modules.account.routes import admin_members
from app.tests.test_group_v1 import headers
from app.tests.test_marketing import h, member

RENEW = {"vip_action": "renew", "vip_days": 30, "note": "续期事务隔离验证"}
KEY = {"Idempotency-Key": "retry-20261227-1234"}


def setup_member(client):
    admin = headers(client)
    owner = member(client, admin, "renew@test.invalid")
    uid = owner["user"]["id"]
    return (
        uid,
        f"/api/v1/admin/members/{uid}",
        admin | KEY | {"X-Vip-Expected-Expiry": "none"},
        h(owner["access_token"]),
    )


def counts(client, uid):
    with client.app.state.session_factory() as db:
        return (
            db.query(Message).filter_by(user_id=uid, kind="vip").count(),
            db.query(EmailJob).filter_by(user_id=uid).count(),
            db.query(Audit).filter_by(user_id=uid, action="admin.update_member").count(),
        )


def test_admin_renew_retry(client):
    uid, path, admin, user = setup_member(client)
    assert client.put(path, headers=user | KEY, json=RENEW).status_code == 403
    first = client.put(path, headers=admin, json=RENEW)
    assert first.status_code == 200
    again = client.put(path, headers=admin, json=RENEW)
    assert again.status_code == 200
    assert first.json()["data"]["vip_until"] == again.json()["data"]["vip_until"]
    assert counts(client, uid) == (1, 1, 1)
    assert client.put(path, headers=admin, json=RENEW | {"vip_days": 90}).status_code == 409
    another = member(client, admin, "renew-other@test.invalid")["user"]["id"]
    assert (
        client.put(f"/api/v1/admin/members/{another}", headers=admin, json=RENEW).status_code == 409
    )
    assert counts(client, another) == (0, 0, 0)
    second = admin | {"Idempotency-Key": "different-explicit-action"}
    assert client.put(
        path, headers=second, json={"vip_action": "revoke", "note": "主动撤销本次权益"}
    ).is_success
    retry = client.put(path, headers=admin, json=RENEW)
    assert retry.is_success and not retry.json()["data"]["is_vip"]
    assert counts(client, uid) == (2, 1, 2)


def test_concurrent_renew(client):
    uid, path, admin, _ = setup_member(client)
    barrier = Barrier(2)

    def renew():
        barrier.wait(timeout=10)
        r = client.put(path, headers=admin, json=RENEW)
        assert r.is_success
        return r.json()["data"]["vip_until"]

    with ThreadPoolExecutor(2) as pool:
        results = [pool.submit(renew) for _ in range(2)]
        assert len({f.result() for f in results}) == 1
    assert counts(client, uid) == (1, 1, 1)


def test_renew_rollback(client, monkeypatch):
    uid, path, admin, _ = setup_member(client)

    def fail(*args, **kwargs):
        raise RuntimeError("audit offline")

    with monkeypatch.context() as patch:
        patch.setattr(admin_members, "audit", fail)
        with pytest.raises(RuntimeError, match="audit offline"):
            client.put(path, headers=admin, json=RENEW)
    assert counts(client, uid) == (0, 0, 0)
    with client.app.state.session_factory() as db:
        assert db.get(User, uid).vip_until is None
    assert client.put(path, headers=admin, json=RENEW).is_success
    assert counts(client, uid) == (1, 1, 1)


def test_legacy_retry_cannot_extend_again(client):
    uid, path, admin, _ = setup_member(client)
    first = client.put(path, headers=admin, json=RENEW).json()["data"]
    legacy = {k: v for k, v in admin.items() if k not in KEY}
    retry = client.put(path, headers=legacy, json=RENEW)
    with client.app.state.session_factory() as db:
        assert admin_members.iso(db.get(User, uid).vip_until) == first["vip_until"]
    assert retry.status_code == 409
    assert counts(client, uid) == (1, 1, 1)


def test_adjustment_lookup(client):
    uid, path, admin, user = setup_member(client)
    lookup = path + "/vip-receipt"
    assert client.get(lookup, headers=user | KEY).status_code == 403
    assert client.get(lookup, headers=admin).json()["data"] == {"recorded": False}
    assert client.put(path, headers=admin, json=RENEW).is_success
    assert client.get(lookup, headers=admin).json()["data"] == {"recorded": True}
    other = member(client, admin, "else@test.invalid")["user"]["id"]
    assert client.get(f"/api/v1/admin/members/{other}/vip-receipt", headers=admin).json()[
        "data"
    ] == {"recorded": False}
    assert counts(client, uid) == (1, 1, 1)


def test_renew_stale_tab_and_lost_response(client):
    uid, path, admin, _ = setup_member(client)
    tab = admin | {"X-Vip-Expected-Expiry": "none"}
    first = client.put(path, headers=tab, json=RENEW).json()["data"]
    second = tab | {"Idempotency-Key": "second-tab-action"}
    assert client.put(path, headers=second, json=RENEW).status_code == 412
    assert counts(client, uid) == (1, 1, 1)
    assert client.put(path, headers=tab, json=RENEW).json()["data"]["replayed"]
    updated = second | {"X-Vip-Expected-Expiry": first["vip_until"]}
    assert client.put(path, headers=updated, json=RENEW).is_success
    assert counts(client, uid) == (2, 2, 2)


def test_different_key_missing_snapshot(client):
    uid, path, admin, _ = setup_member(client)
    tab = admin | {"X-Vip-Expected-Expiry": "none"}
    assert client.put(path, headers=tab, json=RENEW).is_success
    legacy = {k: v for k, v in admin.items() if k != "X-Vip-Expected-Expiry"}
    assert client.put(path, headers=legacy, json=RENEW).json()["data"]["replayed"]
    another = legacy | {"Idempotency-Key": "another-legacy-retry"}
    assert client.put(path, headers=another, json=RENEW).status_code == 412
    assert not client.get(path + "/vip-receipt", headers=another).json()["data"]["recorded"]
    assert counts(client, uid) == (1, 1, 1)
