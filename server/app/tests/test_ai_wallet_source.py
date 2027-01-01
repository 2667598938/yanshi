from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from test_ai_isolated_wallet import wallet, wallet_database
from test_ai_platform_gateway import ADMIN, data, upstream

from app.models import User
from app.models.ai import AIPlatformAudit, AIWalletBucket, AIWalletEvent
from app.serializers import iso
from app.services import ai_model_governance, ai_wallet, ai_wallet_source
from app.time import utcnow


@pytest.mark.parametrize(
    "fault", ["missing", "duplicate", "actor", "amount", "competing_audit", "moved_audit"]
)
def test_lost_grant_receipt_and_corrupt_source(wallet, fault, monkeypatch):
    client, admin, member, _, uid, _, sessions = wallet
    route = ADMIN + "/wallet/grants"
    body = dict(
        user_id=uid, grant_key="op-475", units=200, expires_at=iso(utcnow() + timedelta(hours=1))
    )

    def post(**changes):
        return client.post(route, headers=admin, json=body | changes)

    def fail(*args, **kwargs):
        raise RuntimeError("audit interrupted")

    for prefix in ("manual", "commerce", "campaign", "coupon"):
        assert post(grant_key=prefix + ":1").status_code == 400
    with monkeypatch.context() as patch:
        patch.setattr(ai_model_governance, "record_change", fail)
        with pytest.raises(RuntimeError, match="audit interrupted"):
            post()
    with sessions() as db:
        assert not db.query(AIWalletBucket).count()
    barrier = Barrier(2)

    def submit():
        barrier.wait(timeout=10)
        return data(post())["bucket_id"]

    with ThreadPoolExecutor(2) as pool:
        results = [pool.submit(submit) for _ in range(2)]
        a, b = [r.result(timeout=25) for r in results]
    path = route + "/op-475"
    params = {"user_id": uid}
    assert a == b == data(client.get(path, headers=admin, params=params))["bucket_id"]
    assert client.get(path, headers=member, params=params).status_code == 403
    recovered = data(client.get(route, headers=admin, params=params))["items"]
    assert len(recovered) == 1 and recovered[0]["grant_key"] == "op-475"
    assert post(units=300).status_code == 409
    with sessions.begin() as db:
        event = db.query(AIWalletEvent).filter_by(bucket_id=a).one()
        assert db.query(AIPlatformAudit).filter_by(action="wallet.grant").count() == 1
        if fault == "missing":
            db.delete(event)
        elif fault == "duplicate":
            db.add(
                AIWalletEvent(
                    bucket_id=a,
                    actor_id=event.actor_id,
                    kind="grant",
                    available_delta=0,
                    reserved_delta=0,
                )
            )
        elif fault == "actor":
            event.actor_id = uid
        elif fault in ("competing_audit", "moved_audit"):
            audit = db.query(AIPlatformAudit).filter_by(action="wallet.grant").one()
            if fault == "moved_audit":
                audit.resource_id = str(a + 100)
            else:
                db.add(
                    AIPlatformAudit(
                        actor_id=audit.actor_id,
                        action=audit.action,
                        resource_id=str(a + 100),
                        changes=audit.changes,
                    )
                )
        else:
            event.available_delta = 300
            db.get(AIWalletBucket, a).available = 300
    assert post().status_code == 409
    assert client.get(path, headers=admin, params=params).status_code == 409
    report = data(
        client.get(
            ADMIN + "/wallet/reconciliation", headers=admin, params={**params, "sources": True}
        )
    )["items"][0]
    assert report["consistent"] == (fault != "missing")
    assert not report["source_complete"]
    with sessions() as db:
        assert db.get(AIWalletBucket, a).available == (300 if fault == "amount" else 200)
        assert db.query(AIPlatformAudit).filter_by(action="wallet.grant").count() == (
            2 if fault == "competing_audit" else 1
        )
    assert data(post(grant_key="another"))["bucket_id"] != a


def test_grant_lookup_distinguishes_busy_expired_and_orphan(wallet, monkeypatch):
    client, admin, _, _, uid, _, sessions = wallet
    route = ADMIN + "/wallet/grants"
    now = utcnow()
    payload = dict(
        user_id=uid, grant_key="lookup-475", units=40, expires_at=iso(now + timedelta(hours=2))
    )

    def read():
        return client.get(route + "/lookup-475", headers=admin, params={"user_id": uid})

    def send_grant():
        return client.post(route, headers=admin, json=payload)

    assert read().json()["detail"] == "not_committed"
    with sessions() as db:
        ai_wallet.lock_wallet(db, uid)
        assert read().json()["detail"] == "wallet_busy"
    bid = data(send_grant())["bucket_id"]
    assert data(read())["status"] == "committed"
    monkeypatch.setattr(ai_wallet_source, "utcnow", lambda: now + timedelta(days=1))
    assert data(read())["expired"] is True
    assert data(send_grant())["bucket_id"] == bid
    with sessions.begin() as db:
        db.query(AIWalletEvent).filter_by(bucket_id=bid).delete()
        db.delete(db.get(AIWalletBucket, bid))
    assert read().json()["detail"] == "source_conflict"
    assert send_grant().status_code == 409
    # A restored JSON identifier may have become text. The original key
    # still cannot be declared unused, or authorize a replacement grant.
    with sessions.begin() as db:
        audit = db.query(AIPlatformAudit).filter_by(action="wallet.grant").one()
        audit.changes = audit.changes | {"user_id": str(uid)}
        original = audit.changes.copy()
    lookup = read()
    retry = send_grant()
    assert (lookup.status_code, retry.status_code) == (409, 409)
    assert lookup.json()["detail"] == retry.json()["detail"] == "source_conflict"
    with sessions() as db:
        assert db.query(AIWalletBucket).count() == 0
        assert db.query(AIWalletEvent).count() == 0
        assert db.query(AIPlatformAudit).filter_by(action="wallet.grant").one().changes == original


def test_grant_key_reused_by_different_recipients(wallet):
    client, admin, _, _, uid, _, sessions = wallet
    route = ADMIN + "/wallet/grants"
    with sessions() as db:
        other = db.query(User).filter_by(email="wallet-other@example.com").one().id
    body = dict(grant_key="shared-475", units=12, expires_at=iso(utcnow() + timedelta(hours=1)))
    granted = {}
    for recipient in (uid, other):
        result = data(client.post(route, headers=admin, json=body | {"user_id": recipient}))
        granted[recipient] = result["bucket_id"]
    assert granted[uid] != granted[other]
    for recipient, bid in granted.items():
        params = {"user_id": recipient}
        result = data(client.get(route + "/shared-475", headers=admin, params=params))
        assert result["user_id"] == recipient and result["bucket_id"] == bid
        assert data(client.post(route, headers=admin, json=body | params))["bucket_id"] == bid
    with sessions() as db:
        assert db.query(AIWalletEvent).filter_by(kind="grant").count() == 2


@pytest.mark.parametrize(
    "invalid",
    [
        {"user_id": True},
        {"user_id": 1 << 70},
        {"units": True},
        {"expires_at": "0001-01-01T00:00:00+01:00"},
        {"expires_at": "9999-12-31T23:59:59-01:00"},
    ],
)
def test_grant_validation_never_creates_a_phantom_receipt(wallet, invalid):
    client, admin, _, _, uid, _, sessions = wallet
    url = ADMIN + "/wallet/grants"
    body = dict(
        user_id=uid,
        grant_key="invalid-475",
        units=80,
        expires_at=iso(utcnow() + timedelta(hours=1)),
    )
    response = client.post(url, headers=admin, json=body | invalid)
    assert response.status_code == 400
    with sessions() as db:
        assert db.query(AIWalletBucket).count() == 0
        assert db.query(AIWalletEvent).count() == 0
        assert db.query(AIPlatformAudit).filter_by(action="wallet.grant").count() == 0
    # A rejected request must not occupy the grant key.
    created = data(client.post(url, headers=admin, json=body))
    assert data(client.post(url, headers=admin, json=body)) == created
