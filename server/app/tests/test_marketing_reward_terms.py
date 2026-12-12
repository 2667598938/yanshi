from app.models import MarketingClaim, MarketingEvent
from app.models.ai import AIWalletBucket
from app.tests.test_marketing import create_campaign, h, login, member, publish


def test_review_refuses_changed_reward_terms_without_granting_or_consuming_again(client, monkeypatch):
    from app.services import marketing
    monkeypatch.setattr(marketing, "notify_campaign", lambda *_: 0)
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    m = member(client, admin, "snapshot@example.invalid")
    c = create_campaign(client, admin, auto_approve=False)
    publish(client, admin, c["id"])
    claim_path = f"/api/v1/marketing/campaigns/{c['id']}/claim"
    request = {"idempotency_key":"verified-intent"}
    claim = client.post(claim_path, headers=h(m["access_token"]), json=request).json()["data"]
    review = f"/api/v1/admin/marketing/claims/{claim['claim_no']}/review"
    config = f"/api/v1/admin/marketing/campaigns/{c['id']}"
    for delta in ({"reward_value":{"units":120}}, {"reward_value":{"units":100},"reward_valid_days":7},
                  {"reward_type":"membership_days","reward_value":{"days":7}}):
        assert client.patch(config, headers=admin, json=delta).status_code == 200
        r = client.post(review, headers=admin, json={"decision":"approve","note":"合成复核"})
        assert r.status_code == 409 and "待核" in r.json()["message"]
        replay = client.post(claim_path, headers=h(m["access_token"]), json=request).json()["data"]
        assert replay["claim_no"] == claim["claim_no"] and replay["status"] == "pending"
        assert replay["reward_snapshot"] == claim["reward_snapshot"]
        with client.app.state.session_factory() as db:
            assert db.query(MarketingClaim).filter_by(claim_no=claim["claim_no"]).count() == 1
            assert db.query(MarketingEvent).filter_by(kind="reward",event_key=claim["claim_no"]).count() == 0
            assert db.query(AIWalletBucket).filter_by(grant_key=f"campaign:{c['id']}:{claim['claim_no']}").count() == 0
    assert client.post(review,headers=admin,json={"decision":"reject","note":"合成拒绝"}).json()["data"]["status"] == "rejected"
