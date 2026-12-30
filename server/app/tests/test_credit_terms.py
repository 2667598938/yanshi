"""领取时看到的期限、审核后的发放与额度券兑换。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import MarketingClaim, MarketingCoupon
from app.models.ai import AIWalletBucket, AIWalletEvent
from app.serializers import iso
from app.services import ai_wallet, marketing
from app.tests.test_marketing import create_campaign, h, login, member, publish

API = "/api/v1/marketing"
ADMIN = "/api/v1/admin/marketing"
START = datetime(2026, 12, 28, 23, 30)


@pytest.fixture
def accounts(client):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    buyer = h(member(client, admin, "terms@test.com")["access_token"])
    return admin, buyer


def data(response):
    assert response.status_code == 200, response.text
    return response.json()["data"]


def claim(client, buyer, item, key="credit-first"):
    return client.post(
        f"{API}/campaigns/{item['id']}/claim",
        headers=buyer,
        json={"idempotency_key": key, "expected_version": item["version"]},
    )


def test_pending_grant_uses_original_days_but_starts_on_approval(client, accounts, monkeypatch):
    admin, buyer = accounts
    item = create_campaign(client, admin, reward_valid_days=7, auto_approve=False)
    shown = publish(client, admin, item["id"])
    assert shown["token_valid_days"] == 7
    pending = data(claim(client, buyer, shown))
    assert pending["status"] == "pending"
    assert pending["created_at"].endswith("Z")
    listed = data(client.get(API + "/campaigns", headers=buyer))[0]
    assert listed["eligible"] is False and "次数" in listed["reason"]
    assert data(client.get(API + "/campaigns", headers=admin))[0]["eligible"] is True
    assert pending["reward_snapshot"]["valid_days"] == 7
    assert "token_expires_at" not in pending["reward_snapshot"]
    changed = data(
        client.patch(
            f"{ADMIN}/campaigns/{item['id']}", headers=admin, json={"reward_valid_days": 2}
        )
    )
    assert changed["token_valid_days"] == 2
    assert data(claim(client, buyer, shown))["claim_no"] == pending["claim_no"]
    stale = claim(client, buyer, shown, "other-claim")
    assert stale.status_code == 409 and "已更新" in stale.text
    monkeypatch.setattr(marketing, "utcnow", lambda: START)
    granted = data(
        client.post(
            f"{ADMIN}/claims/{pending['claim_no']}/review",
            headers=admin,
            json={"decision": "approve"},
        )
    )
    deadline = iso(START + timedelta(days=7))
    assert granted["granted_at"] == iso(START)
    assert granted["reward_snapshot"]["token_expires_at"] == deadline
    assert (
        data(client.get(API + "/claims", headers=buyer))[0]["reward_snapshot"]["token_expires_at"]
        == deadline
    )
    with client.app.state.session_factory() as db:
        assert iso(db.scalar(select(AIWalletBucket)).expires_at) == deadline


def test_zero_duration_keeps_legacy_30_days(client, accounts, monkeypatch):
    admin, buyer = accounts
    item = create_campaign(client, admin, reward_valid_days=0)
    shown = publish(client, admin, item["id"])
    assert data(client.get(API + "/campaigns", headers=buyer))[0]["token_valid_days"] == 30
    monkeypatch.setattr(marketing, "utcnow", lambda: START)
    result = data(claim(client, buyer, shown))
    assert result["reward_snapshot"]["token_expires_at"] == iso(START + timedelta(days=30))


def test_old_grant_deadline_is_normalized_only_on_read(client, accounts):
    admin, buyer = accounts
    item = create_campaign(client, admin, per_user_limit=2)
    shown = publish(client, admin, item["id"])
    data(claim(client, buyer, shown))
    assert data(client.get(API + "/campaigns", headers=buyer))[0]["eligible"] is True
    for stamp, expected in [(START.isoformat(), iso(START)), ("invalid", None)]:
        with client.app.state.session_factory.begin() as db:
            row = db.scalar(select(MarketingClaim))
            row.reward_snapshot = {**row.reward_snapshot, "token_expires_at": stamp}
        result = data(client.get(API + "/claims", headers=buyer))[0]
        assert result["reward_snapshot"]["token_expires_at"] == expected
        with client.app.state.session_factory() as db:
            assert db.scalar(select(MarketingClaim)).reward_snapshot["token_expires_at"] == stamp


@pytest.mark.parametrize("expired", [False, True])
def test_token_coupon_has_separate_redeem_and_wallet_deadlines(
    client, accounts, monkeypatch, expired
):
    admin, buyer = accounts
    item = create_campaign(
        client,
        admin,
        reward_type="coupon",
        reward_value={"kind": "token_units", "units": 70},
        reward_valid_days=3,
    )
    shown = publish(client, admin, item["id"])
    assert shown["token_valid_days"] == 30
    monkeypatch.setattr(marketing, "utcnow", lambda: START)
    ticket = data(claim(client, buyer, shown))["coupon"]
    assert ticket["expires_at"] == iso(START + timedelta(days=3))
    assert ticket["token_valid_days"] == 30
    assert not ticket.get("token_expires_at")
    when = START + timedelta(days=3 if expired else 2)
    monkeypatch.setattr(marketing, "utcnow", lambda: when)
    path = f"{API}/coupons/{ticket['code']}/redeem"
    if expired:
        assert data(client.get(API + "/coupons", headers=buyer))[0]["status"] == "expired"
        assert client.post(path, headers=buyer).status_code == 409
        with client.app.state.session_factory() as db:
            assert db.scalar(select(AIWalletBucket)) is None
        return
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client.post(path, headers=buyer), range(2)))
    assert sorted(r.status_code for r in results) == [200, 409]
    result = data(next(r for r in results if r.is_success))
    deadline = iso(when + timedelta(days=30))
    assert result["token_expires_at"] == deadline
    assert result["expires_at"] == ticket["expires_at"]
    with client.app.state.session_factory.begin() as db:
        assert iso(db.scalars(select(AIWalletBucket)).one().expires_at) == deadline
        # Historical wallet expiry is authoritative even if the coupon was used on a different day.
        db.scalar(select(MarketingCoupon)).used_at = START
    for prefix, headers in [(API, buyer), (ADMIN, admin)]:
        assert (
            data(client.get(prefix + "/coupons", headers=headers))[0]["token_expires_at"]
            == deadline
        )
        assert (
            data(client.get(prefix + "/claims", headers=headers))[0]["coupon"]["token_expires_at"]
            == deadline
        )
    assert data(client.get(API + "/coupons", headers=admin)) == []


def test_expired_campaign_credit_is_not_restored_by_replay(client, accounts, monkeypatch):
    admin, buyer = accounts
    item = create_campaign(client, admin, reward_valid_days=7)
    shown = publish(client, admin, item["id"])
    now = START
    monkeypatch.setattr(marketing, "utcnow", lambda: now)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: now)
    receipt = data(claim(client, buyer, shown))
    sessions = client.app.state.session_factory
    deadline = START + timedelta(days=7)
    with sessions() as db:
        bucket = db.scalars(select(AIWalletBucket)).one()
        uid = bucket.user_id
        assert bucket.grant_key == f"campaign:{item['id']}:{receipt['claim_no']}"
        assert bucket.scope == "general"
        assert iso(bucket.expires_at) == receipt["reward_snapshot"]["token_expires_at"]
        now = deadline - timedelta(microseconds=1)
        assert ai_wallet.balance(db, uid)["available"] == 100
        now = deadline
        assert ai_wallet.balance(db, uid)["available"] == 0
    ai_wallet.sweep_expired(sessions)
    assert data(claim(client, buyer, shown))["claim_no"] == receipt["claim_no"]
    ai_wallet.sweep_expired(sessions)
    with sessions() as db:
        assert db.scalars(select(AIWalletBucket)).one().available == 0
        ledger = db.scalars(select(AIWalletEvent).order_by(AIWalletEvent.id))
        assert [(e.kind, e.available_delta) for e in ledger] == [("grant", 100), ("expire", -100)]
