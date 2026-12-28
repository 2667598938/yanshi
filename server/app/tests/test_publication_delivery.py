from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select

from app.models import MarketingEvent, Message
from app.tests.test_marketing import create_campaign, publish
from app.tests.test_notices import create_notice, h, login, member
from app.tests.test_notices import publish as announce

API = "/api/v1/marketing/campaigns"
ADMIN = "/api/v1/admin/marketing"


@pytest.fixture
def people(client):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    users = [member(client, admin, f"delivery{i}@test.com") for i in range(2)]
    return admin, [h(u["access_token"]) for u in users], users[0]["user"]["id"]


def test_positions_isolation_and_daily_counts(client, people):
    admin, users, uid = people
    obj = create_campaign(
        client, admin, placements=["home", "me"], audience="user", audience_value=[uid]
    )
    cid = obj["id"]
    publish(client, admin, cid)

    def feed(position):
        return client.get(API + "?placement=" + position, headers=users[0]).json()["data"]

    with ThreadPoolExecutor(2) as pool:
        feeds = list(pool.map(feed, ["home", "me"]))
    assert feeds[0] == feeds[1] and feeds[0][0]["id"] == cid
    assert "unit_cost_cents" not in feeds[0][0]
    assert not feed("activity") and not feed("vip")
    assert feed(f"all&campaign_id={cid}") == feeds[0]
    assert not client.get(API + f"?campaign_id={cid}", headers=users[1]).json()["data"]
    assert (
        client.post(API + f"/{cid}/event", headers=users[1], json={"kind": "click"}).status_code
        == 403
    )
    with client.app.state.session_factory() as db:
        assert (
            len(db.scalars(select(MarketingEvent).where(MarketingEvent.campaign_id == cid)).all())
            == 1
        )
        message = db.scalar(
            select(Message).where(Message.user_id == uid, Message.kind == "campaign")
        )
        assert message.link == f"/activities?campaign={cid}"
    client.post(
        ADMIN + f"/campaigns/{cid}/status", headers=admin, json={"status": "paused"}
    ).raise_for_status()
    assert not feed("home") and not feed(f"all&campaign_id={cid}")
    all_places = create_campaign(client, admin, code="other", placements=["all"], send_inbox=False)
    publish(client, admin, all_places["id"])
    assert all(feed(pos)[0]["id"] == all_places["id"] for pos in ("home", "me", "vip", "activity"))
    n = create_notice(client, admin, send_inbox=False, placements=["top"])
    announce(client, admin, n["id"])
    path = "/api/v1/notices/active?placement="
    assert client.get(path + "top", headers=users[0]).json()["data"][0]["id"] == n["id"]
    assert not client.get(path + "message", headers=users[0]).json()["data"]


def submit(client, cid, user, key):
    return client.post(API + f"/{cid}/claim", headers=user, json={"idempotency_key": key})


@pytest.mark.parametrize("quota,budget", [(1, 0), (0, 100)])
def test_last_reward_and_snapshot(client, people, quota, budget):
    admin, users, _ = people
    cid = create_campaign(
        client, admin, auto_approve=False, total_quota=quota, budget_cents=budget
    )["id"]
    publish(client, admin, cid)
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda u: submit(client, cid, u, "last-share-01"), users))
    assert sorted(r.status_code for r in replies) == [200, 409]
    index = next(i for i, r in enumerate(replies) if r.status_code == 200)
    row = replies[index].json()["data"]
    assert "cost_cents" not in row and "user_id" not in row
    pending = client.get(ADMIN + "/claims", headers=admin).json()["data"][0]
    assert pending["user_id"] and pending["cost_cents"] == 100
    client.patch(
        ADMIN + f"/campaigns/{cid}", headers=admin, json={"reward_value": {"units": 999}}
    ).raise_for_status()

    def approve(_):
        return client.post(
            ADMIN + "/claims/" + row["claim_no"] + "/review",
            headers=admin,
            json={"decision": "approve"},
        )

    with ThreadPoolExecutor(2) as pool:
        assert sorted(r.status_code for r in pool.map(approve, range(2))) == [200, 409]
    retry = submit(client, cid, users[index], "last-share-01").json()["data"]
    assert retry["claim_no"] == row["claim_no"] and retry["reward_snapshot"]["token_units"] == 100


def test_manual_confirmation_needs_receipt(client, people):
    admin, users, _ = people
    cid = create_campaign(client, admin, reward_type="manual", reward_value={})["id"]
    publish(client, admin, cid)
    row = submit(client, cid, users[0], "manual-claim-01").json()["data"]
    path = ADMIN + "/claims/" + row["claim_no"] + "/review"
    assert client.post(path, headers=admin, json={"decision": "approve"}).status_code == 400
    assert (
        client.post(
            path, headers=users[0], json={"decision": "approve", "note": "测试"}
        ).status_code
        == 403
    )
    client.post(
        path, headers=admin, json={"decision": "approve", "note": "读书会材料已交付"}
    ).raise_for_status()
    receipt = client.get("/api/v1/marketing/claims", headers=users[0]).json()["data"][0]
    assert receipt["note"] == "读书会材料已交付"
    assert receipt["reward_snapshot"]["manual_confirmed"]


def test_publish_only_after_matching_preview(client, people):
    admin, users, _ = people
    n = create_notice(client, admin)
    c = create_campaign(client, admin)
    for path, body in [
        (f"/api/v1/admin/notices/{n['id']}/publish?expected_version=987", {}),
        (ADMIN + f"/campaigns/{c['id']}/status", {"status": "published", "expected_version": 987}),
    ]:
        assert client.post(path, headers=admin, json=body).status_code == 409
    assert not client.get(API, headers=users[0]).json()["data"]
    assert not client.get("/api/v1/notices/active", headers=users[0]).json()["data"]
    assert (
        client.patch(
            ADMIN + f"/campaigns/{c['id']}", headers=admin, json={"reward_value": {"units": "abc"}}
        ).status_code
        == 400
    )
