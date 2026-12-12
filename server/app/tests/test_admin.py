"""后台管理（v0.3-f）测试。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member

ADMIN = {"email": "admin@test.com", "password": "Admin2028"}


def h(t):
    return {"Authorization": "Bearer " + t}


def make_member(client, ah, email="adm1@test.com", name="后台成员"):
    r = synthetic_member(
        client,
        {"email": email, "nickname": name, "password": "Friend2028"},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_member_lifecycle(client):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    m = make_member(client, ah)
    mid = m["id"]

    # 改名
    r = client.put(f"/api/v1/admin/members/{mid}", headers=ah, json={"nickname": "新名字"})
    assert r.status_code == 200 and r.json()["data"]["nickname"] == "新名字"

    # 封禁后无法登录
    assert (
        client.put(
            f"/api/v1/admin/members/{mid}", headers=ah, json={"status": "banned"}
        ).status_code
        == 200
    )
    banned = client.post(
        "/api/v1/auth/login", json={"email": "adm1@test.com", "password": "Friend2028"}
    )
    assert banned.status_code in (403, 401), banned.text

    # 解封后可登录
    assert (
        client.put(
            f"/api/v1/admin/members/{mid}", headers=ah, json={"status": "active"}
        ).status_code
        == 200
    )
    assert login(client, "adm1@test.com", "Friend2028")["access_token"]

    # 管理员不可代设；原密码仍可使用。
    assert (
        client.post(
            f"/api/v1/admin/members/{mid}/reset-password",
            headers=ah,
            json={"new_password": "NewPass2028"},
        ).status_code
        == 403
    )
    # 账号只可封禁，不能清理学习数据。
    assert client.delete(f"/api/v1/admin/members/{mid}", headers=ah).status_code == 403
    assert any(
        x["id"] == mid for x in client.get("/api/v1/admin/members", headers=ah).json()["data"]
    )
    assert login(client, "adm1@test.com", "Friend2028")["access_token"]


def test_announcement_crud_and_public(client):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])

    r = client.post("/api/v1/admin/announcements", headers=ah, json={"content": "本周六模考"})
    assert r.status_code == 200, r.text
    aid = r.json()["data"]["id"]

    pub = client.get("/api/v1/announcements")
    assert pub.status_code == 200
    assert any(a["id"] == aid for a in pub.json()["data"])

    # 下线
    assert (
        client.put(
            f"/api/v1/admin/announcements/{aid}", headers=ah, json={"is_active": False}
        ).status_code
        == 200
    )
    assert all(a["id"] != aid for a in client.get("/api/v1/announcements").json()["data"])

    # 删除
    assert client.delete(f"/api/v1/admin/announcements/{aid}", headers=ah).status_code == 200


def test_overview_export_audit_config(client):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    make_member(client, ah, "adm2@test.com", "大盘成员")

    ov = client.get("/api/v1/admin/overview", headers=ah)
    assert ov.status_code == 200, ov.text
    data = ov.json()["data"]
    assert data["member_count"] == 2
    assert data["room_member_count"] == 1  # Creating an account grants no room membership.
    assert "total_focus_sec" not in data and "attachment_bytes" in data

    ex = client.get("/api/v1/admin/export", headers=ah)
    assert ex.status_code == 200
    assert "records" in ex.json()["data"] and "users" in ex.json()["data"]

    logs = client.get("/api/v1/admin/audit-logs", headers=ah)
    assert logs.status_code == 200 and isinstance(logs.json()["data"], list)

    cfg = client.put(
        "/api/v1/admin/config",
        headers=ah,
        json={"registration_open": True, "site_name": "研时测试"},
    )
    assert cfg.status_code == 200, cfg.text
    pub = client.get("/api/v1/config/public").json()["data"]
    assert pub["registration_open"] is True and pub["site_name"] == "研时测试"


def test_non_admin_forbidden(client):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    make_member(client, ah, "adm3@test.com", "普通成员")
    mh = h(login(client, "adm3@test.com", "Friend2028")["access_token"])
    assert client.get("/api/v1/admin/overview", headers=mh).status_code == 403


def test_no_delegated_password_and_self_recovery_revokes_sessions(client, monkeypatch):
    from sqlalchemy import select

    from app.models import RefreshToken, User
    from app.services.transient import digest

    email = "23840001@qq.com"
    m = make_member(client, {}, email)
    admin = h(login(client, **ADMIN)["access_token"])
    sessions = [login(client, email, "Friend2028") for _ in range(2)]
    cfg = client.app.state.settings
    cfg.environment = "production"
    sent = []
    monkeypatch.setattr("app.routers.auth.deliver", lambda *args: sent.append(args))
    for who in (admin, h(sessions[0]["access_token"])):
        for endpoint, payload in [
            (
                "/api/v1/admin/members",
                {"email": "23840002@qq.com", "nickname": "新成员", "password": "AdminSets2028"},
            ),
            (f"/api/v1/admin/members/{m['id']}/reset-password", {"new_password": "AdminSets2028"}),
        ]:
            assert client.post(endpoint, headers=who, json=payload).status_code == 403
    for address in (email, "23849999@qq.com"):
        response = client.post("/api/v1/auth/email-code", json={"email": address, "scene": "reset"})
        assert response.status_code == 200 and response.json()["data"] == {"sent": True}
    assert len(sent) == 1 and sent[0][1] == email
    import re

    code = re.search(r"验证码是 (\d{6})", sent[0][3]).group(1)
    body = {"email": email, "code": code, "password": "OwnerOnly2028"}
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 200
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 400
    for session in sessions:
        assert client.get("/api/v1/auth/me", headers=h(session["access_token"])).status_code == 401
    with client.app.state.session_factory() as db:
        assert db.scalar(select(User).where(User.email == "23840002@qq.com")) is None
        tokens = db.scalars(select(RefreshToken).where(RefreshToken.user_id == m["id"])).all()
        assert len(tokens) >= 2 and all(r.revoked_at for r in tokens)
    assert login(client, email, "OwnerOnly2028")["user"]["id"] == m["id"]
    # A stale non-QQ pre-rollout code cannot mutate a production account.
    client.app.state.transient.set("reset-code:" + digest(ADMIN["email"]), digest("987654"), 300)
    assert (
        client.post(
            "/api/v1/auth/reset-password", json={**body, "email": ADMIN["email"], "code": "987654"}
        ).status_code
        == 400
    )
