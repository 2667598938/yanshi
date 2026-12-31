"""Persist exactly one audit per mutation, in the transaction that grants the reward."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.errors import ApiError
from app.models import User, UserSegment
from app.models.marketing import MarketingCampaign, MarketingClaim, MarketingCoupon
from app.models.system import Audit
from app.routers import marketing, segments
from app.tests.test_help import admin_headers
from app.tests.test_marketing import create_campaign, publish
from app.tests.test_operations import h, member

BASE = "/api/v1/marketing"
ADMIN = "/api/v1/admin/marketing"
SEGMENTS = "/api/v1/admin/segments"
SEGMENT = {"code": "audit_test", "name": "测试分群", "rules": {"has_support": True}}


def read_audit(client, admin, action, actor):
    with client.app.state.session_factory() as db:
        entry = db.query(Audit).filter_by(action=action).one()
        assert entry.actor_id == entry.user_id == actor
        expected = entry.detail
    result = client.get(
        "/api/v1/admin/audit-logs", headers=admin, params={"action": action, "actor_id": actor}
    )
    assert result.is_success
    rows = [x for x in result.json()["data"] if x["action"] == action]
    assert len(rows) == 1
    assert rows[0]["actor_id"] == actor and rows[0]["detail"] == expected
    return expected


def setup_claim(client, auto):
    admin = admin_headers(client)
    person = member(client, admin)
    buyer = h(person["access_token"])
    row = create_campaign(
        client,
        admin,
        code="audit_coupon",
        activity_type="coupon",
        reward_type="coupon",
        reward_value={"kind": "membership_days", "days": 3},
        auto_approve=auto,
    )
    publish(client, admin, row["id"])

    def claim():
        return client.post(
            f"{BASE}/campaigns/{row['id']}/claim",
            headers=buyer,
            json={"idempotency_key": "claim-audit-retry"},
        )

    return admin, buyer, person["user"]["id"], row["id"], claim


def test_claim_replay_and_redemption_visible_after_response(client):
    admin, buyer, uid, cid, claim = setup_claim(client, True)
    gate = Barrier(2)

    def run(_):
        gate.wait(timeout=10)
        return claim().json()["data"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(run, range(2))
    assert first["claim_no"] == second["claim_no"]
    ticket = first["coupon"]
    url = f"{BASE}/coupons/{ticket['code']}/redeem"
    assert client.post(url, headers=buyer).is_success
    assert client.post(url, headers=buyer).status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(MarketingClaim).count() == 1
        assert db.query(MarketingCoupon).one().status == "used"
        assert db.get(User, uid).vip_until is not None
    detail = read_audit(client, admin, "marketing.claim", uid)
    assert str(cid) in detail and first["claim_no"] in detail and "granted" in detail
    assert "claim-audit-retry" not in detail
    redeemed = read_audit(client, admin, "marketing.coupon.redeem", uid)
    assert str(ticket["id"]) in redeemed and "used" in redeemed and ticket["code"] not in redeemed


@pytest.mark.parametrize("decision,end", [("approve", "granted"), ("reject", "rejected")])
def test_review_result_is_audited_once(client, decision, end):
    admin, _, uid, _, claim = setup_claim(client, False)
    number = claim().json()["data"]["claim_no"]
    url = f"{ADMIN}/claims/{number}/review"
    result = client.post(url, headers=admin, json={"decision": decision})
    assert result.json()["data"]["status"] == end
    assert client.post(url, headers=admin, json={"decision": decision}).status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(MarketingCoupon).count() == int(decision == "approve")
    actor = client.get("/api/v1/auth/me", headers=admin).json()["data"]["id"]
    detail = read_audit(client, admin, "admin.marketing.claim_review", actor)
    assert all(x in detail for x in [number, decision, end])
    assert "pending" in read_audit(client, admin, "marketing.claim", uid)


def test_segment_audits_survive_request(client):
    admin = admin_headers(client)
    actor = client.get("/api/v1/auth/me", headers=admin).json()["data"]["id"]
    created = client.post(SEGMENTS, headers=admin, json=SEGMENT).json()["data"]
    path = f"{SEGMENTS}/{created['id']}"
    updated = client.patch(path, headers=admin, json={"name": "修改分群"}).json()["data"]
    disabled = client.delete(path, headers=admin).json()["data"]
    assert not disabled["enabled"]
    for action, row in [("create", created), ("update", updated), ("disable", disabled)]:
        detail = read_audit(client, admin, "admin.segment." + action, actor)
        assert str(row["id"]) in detail and f"v{row['version']}" in detail


def fail_audit(db, *args, **kwargs):
    db.flush()
    raise ApiError(503, 50301, "模拟审计写入失败")


@pytest.mark.parametrize("stage", ["claim", "redeem", "approve", "reject"])
def test_audit_failure_leaves_no_partial_reward(client, monkeypatch, stage):
    admin, buyer, uid, _, claim = setup_claim(client, stage in {"claim", "redeem"})
    if stage != "claim":
        data = claim().json()["data"]
    with monkeypatch.context() as patch:
        patch.setattr(marketing, "audit", fail_audit)
        if stage == "claim":
            response = claim()
        elif stage == "redeem":
            response = client.post(f"{BASE}/coupons/{data['coupon']['code']}/redeem", headers=buyer)
        else:
            response = client.post(
                f"{ADMIN}/claims/{data['claim_no']}/review", headers=admin, json={"decision": stage}
            )
        assert response.status_code == 503
    with client.app.state.session_factory() as db:
        assert db.get(User, uid).vip_until is None
        if stage == "claim":
            assert db.query(MarketingClaim).count() == 0
        elif stage == "redeem":
            assert db.query(MarketingCoupon).one().status == "active"
        else:
            assert db.query(MarketingClaim).one().status == "pending"
        if stage != "redeem":
            assert db.query(MarketingCoupon).count() == 0


def test_segment_and_campaign_rollback(client, monkeypatch):
    admin = admin_headers(client)
    with monkeypatch.context() as patch:
        patch.setattr(segments, "audit", fail_audit)
        assert client.post(SEGMENTS, headers=admin, json=SEGMENT).status_code == 503
    with client.app.state.session_factory() as db:
        assert db.query(UserSegment).count() == 0
    row = create_campaign(client, admin)
    with monkeypatch.context() as patch:
        patch.setattr(marketing, "audit", fail_audit)
        result = client.patch(
            f"{ADMIN}/campaigns/{row['id']}", headers=admin, json={"title": "中断的更新"}
        )
        assert result.status_code == 503
    with client.app.state.session_factory() as db:
        assert db.get(MarketingCampaign, row["id"]).title == row["title"]
        assert db.query(Audit).filter_by(action="admin.marketing.update").count() == 0


@pytest.mark.parametrize("operation", ["update", "disable"])
def test_segment_edit_rollback(client, monkeypatch, operation):
    admin = admin_headers(client)
    created = client.post(SEGMENTS, headers=admin, json=SEGMENT).json()["data"]
    path = f"{SEGMENTS}/{created['id']}"
    with monkeypatch.context() as patch:
        patch.setattr(segments, "audit", fail_audit)
        if operation == "disable":
            response = client.delete(path, headers=admin)
        else:
            response = client.patch(path, headers=admin, json={"name": "中断的修改"})
        assert response.status_code == 503
    with client.app.state.session_factory() as db:
        segment = db.get(UserSegment, created["id"])
        assert segment.enabled and segment.name == created["name"]
        assert segment.version == created["version"]
        assert db.query(Audit).filter_by(action="admin.segment." + operation).count() == 0


def test_rejected_write_does_not_create_ghost_audit(client):
    admin = admin_headers(client)
    assert client.post(SEGMENTS, headers=admin, json=SEGMENT).is_success
    assert client.post(SEGMENTS, headers=admin, json=SEGMENT).status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(UserSegment).count() == 1
        assert db.query(Audit).filter_by(action="admin.segment.create").count() == 1


def test_server_request_id_survives_retry_and_filters_audit(client, monkeypatch):
    from uuid import UUID, uuid4

    admin, _, _, cid, claim = setup_claim(client, False)
    with monkeypatch.context() as patch:
        patch.setattr(marketing, "audit", fail_audit)
        assert claim().status_code == 503
    accepted = claim().json()
    replay = claim().json()
    assert replay["request_id"] is None
    number = accepted["data"]["claim_no"]
    assert number == replay["data"]["claim_no"]
    supplied = str(uuid4())
    review = client.post(
        f"{ADMIN}/claims/{number}/review",
        headers={**admin, "X-Request-Id": supplied},
        json={"decision": "approve"},
    ).json()
    segment = client.post(SEGMENTS, headers=admin, json=SEGMENT).json()
    expected = [
        (accepted, "marketing.claim", f"{cid}:{number}"),
        (review, "admin.marketing.claim_review", number),
        (segment, "admin.segment.create", str(segment["data"]["id"])),
    ]
    assert len({item["request_id"] for item, _, _ in expected}) == 3
    url = "/api/v1/admin/audit-logs"
    assert client.get(url, headers=admin, params={"request_id": supplied}).json()["data"] == []
    for result, action, target in expected:
        rid = result["request_id"]
        assert UUID(rid).version == 4
        with client.app.state.session_factory() as db:
            entry = db.query(Audit).filter_by(action=action).one()
            assert entry.detail.startswith(f"request_id={rid} {target}:")
            assert "claim-audit-retry" not in entry.detail
            audit_id = entry.id
        rows = client.get(url, headers=admin, params={"request_id": rid}).json()["data"]
        assert [row["id"] for row in rows] == [audit_id]
        assert rows[0]["action"] == action
