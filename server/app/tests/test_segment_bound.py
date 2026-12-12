"""Synthetic audience resolution only. Never dispatch a message."""
import pytest
from app.errors import ApiError
from app.models import Message, UserSegment
from app.services import segments
from app.tests.test_segments import h, login, member


def test_scan_limit_never_appears_as_complete_count_or_recipient_set(client, monkeypatch):
    # Test-scale cut-off: production bound remains 10,000.
    monkeypatch.setattr(segments, "MAX_CANDIDATES", 2, raising=False)
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    a = member(client, admin, "one@example.invalid")["user"]["id"]
    b = member(client, admin, "two@example.invalid")["user"]["id"]
    path = "/api/v1/admin/segments"
    existing = client.post(path, headers=admin, json={"code":"existing","name":"测试群","rules":{}}).json()["data"]
    factory = client.app.state.session_factory
    with factory() as db:
        assert segments.resolve_codes(db, ["existing", "existing"]) == {a, b}
    member(client, admin, "three@example.invalid")
    with factory() as db:
        before = db.query(Message).count()
        with pytest.raises(ApiError):
            segments.members_for_rules(db, {}, limit=2)
        with pytest.raises(ApiError) as rejected:
            segments.resolve_codes(db, ["existing", "existing"])
        assert rejected.value.status == 409
    for res in (client.post(path+"/preview",headers=admin,json={"rules":{}}),
                client.get(path+f"/{existing['id']}/members",headers=admin),
                client.post(path,headers=admin,json={"code":"unsaved","name":"应拒绝","rules":{}}),
                client.patch(path+f"/{existing['id']}",headers=admin,json={"name":"不能误保存"})):
        assert res.status_code == 409 and res.json()["data"] is None
    with factory() as db:
        assert db.query(UserSegment).filter_by(code="unsaved").count() == 0
        row = db.get(UserSegment, existing["id"])
        assert row.name == "测试群" and row.version == existing["version"]
        assert db.query(Message).count() == before


def test_member_feeds_evaluate_only_self_even_beyond_batch_limit(client, monkeypatch):
    from app.models import MarketingCampaign, Notice, User
    from app.tests.test_segments import create_campaign
    monkeypatch.setattr(segments, "MAX_CANDIDATES", 2)
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    a = member(client, admin, "s1@example.invalid")
    member(client, admin, "s2@example.invalid")
    code = "active_vips"
    assert client.post("/api/v1/admin/segments", headers=admin,
                       json={"code":code, "name":"模拟会员", "rules":{"vip":"active"}}).status_code == 200
    c = member(client, admin, "s3@example.invalid")
    draft = client.post("/api/v1/admin/notices", headers=admin, json={
        "title":"fixture notice", "content":"fixture only", "audience":"segment",
        "audience_value":[code,code], "placements":["home","message"]}).json()["data"]
    campaign = create_campaign(client, admin, code).json()["data"]
    factory = client.app.state.session_factory
    # Published synthetic fixtures only. Never call a publish/claim/notify endpoint.
    with factory() as db:
        db.get(Notice, draft["id"]).status = "published"
        db.get(MarketingCampaign, campaign["id"]).status = "published"
        db.get(User, c["user"]["id"]).vip_permanent = True
        db.commit()
        before = db.query(Message).count()
    for session, expected in ((c, True), (a, False), (c, True)):
        headers = h(session["access_token"])
        for path, target in (("/api/v1/notices/active", draft), ("/api/v1/marketing/campaigns", campaign)):
            r = client.get(path, headers=headers)
            assert r.status_code == 200
            assert sum(row["id"] == target["id"] for row in r.json()["data"]) == int(expected)
    with factory() as db:
        assert db.query(Message).count() == before
        with pytest.raises(ApiError):
            segments.resolve_codes(db, [code, code])
