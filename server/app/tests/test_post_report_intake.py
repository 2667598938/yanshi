from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member


def test_flagged_post_intake_and_minimal_pending_queue(client):
    def header(email, password):
        return {"Authorization": "Bearer " + login(client, email, password)["access_token"]}

    for name in ("author", "reader"):
        synthetic_member(
            client, {"email": f"{name}@test.com", "nickname": name, "password": "Member2028"}
        )
    ah = header("author@test.com", "Member2028")
    rh = header("reader@test.com", "Member2028")
    admin = header("admin@test.com", "Admin2028")
    post = client.post("/api/v1/posts", headers=ah, json={"content": "合成学习记录"}).json()["data"]
    link = "/api/v1/posts/" + str(post["id"])
    assert "report_intake" not in client.get(link, headers=rh).json()["data"]
    assert (
        "post_reports"
        not in client.get("/api/v1/admin/cockpit", headers=admin).json()["data"]["queues"]
    )
    assert client.post(link + "/reports", headers=rh, json={"reason": "other"}).status_code == 403
    client.app.state.settings.features += ",post_report_intake"
    assert client.get(link, headers=rh).json()["data"]["report_intake"] == {"receipt": None}
    first = client.post(link + "/reports", headers=rh, json={"reason": "other"}).json()["data"]
    again = client.post(link + "/reports", headers=rh, json={"reason": "other"}).json()["data"]
    assert first == again and first["status"] == "pending"
    assert client.get(link, headers=rh).json()["data"]["report_intake"] == {
        "receipt": first["receipt"]
    }
    assert client.get(link, headers=ah).json()["data"]["content"] == "合成学习记录"
    assert (
        client.get("/api/v1/admin/cockpit", headers=admin).json()["data"]["queues"]["post_reports"]
        == 1
    )
    items = client.get("/api/v1/admin/post-reports", headers=admin).json()["data"]["items"]
    assert len(items) == 1 and set(items[0]) == {
        "post_id",
        "reason",
        "rule_version",
        "receipt",
        "created_at",
    }
    assert items[0]["receipt"] == first["receipt"] and items[0]["post_id"] == post["id"]


def test_candidate_intake_flag_does_not_activate_outside_preview(client):
    settings = client.app.state.settings
    settings.features = "text_room,post_report_intake"
    for env in ("production", "unrecognized"):
        settings.environment = env
        assert settings.enabled_features == ["text_room"]
        public = client.get("/api/v1/config/public").json()["data"]
        assert public["features"] == ["text_room"]
        # Both registered paths remain closed, including before any write or queue lookup.
        assert (
            client.post("/api/v1/posts/1/reports", json={"reason": "other"}).json()["code"] == 40310
        )
        assert client.get("/api/v1/admin/post-reports").json()["code"] == 40310
    settings.environment = "staging"
    assert settings.enabled_features == ["text_room", "post_report_intake"]
