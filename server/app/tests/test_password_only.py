"""应急登录总开关：开启时只剩密码登录；默认策略另见公开邮箱用例。"""

from app.config import Settings
from app.services.transient import digest
from app.tests.conftest import login, read_latest_code
from app.tests.member_fixtures import synthetic_member


def test_default_policy_is_qq_email_code_password_and_registration():
    settings = Settings(_env_file=None)
    assert settings.auth_password_only is False
    assert settings.auth_channels == "email"
    assert settings.auth_email_domains == "qq.com"
    assert settings.registration_open is True


def test_beta_blocks_all_other_login_paths_even_existing_codes(client):
    settings = client.app.state.settings
    settings.auth_password_only = True
    settings.auth_channels = "email,qq,wechat,phone"
    config = client.get("/api/v1/config/public").json()["data"]
    assert config["auth_password_only"] is True
    assert config["registration_open"] is False
    assert config["enabled_auth_channels"] == ["email"]
    store = client.app.state.transient
    store.set("login-code:" + digest("admin@test.com"), digest("123456"), 300)
    store.set("oauth-ticket:" + digest("old-ticket"), "{}", 120)
    for path, body in [
        ("/auth/email-code", {"email": "admin@test.com", "scene": "login"}),
        ("/auth/email-code", {"email": "new@test.com", "scene": "register"}),
        (
            "/auth/email-login",
            {
                "email": "admin@test.com",
                "code": "123456",
                "accepted_terms": True,
                "document_set_id": client.get("/api/v1/legal").json()["data"]["document_set_id"],
            },
        ),
        (
            "/auth/register",
            {
                "email": "new@test.com",
                "password": "Password2026",
                "nickname": "新同学",
                "code": "123456",
                "accepted_terms": True,
                "document_set_id": client.get("/api/v1/legal").json()["data"]["document_set_id"],
            },
        ),
        ("/auth/phone/send-code", {"phone": "13800138000"}),
        ("/auth/phone/verify-code", {"phone": "13800138000", "code": "123456"}),
        ("/auth/oauth/exchange", {"ticket": "old-ticket"}),
    ]:
        response = client.post("/api/v1" + path, json=body)
        assert response.status_code == 403, (path, response.text)
    for provider in ["qq", "wechat"]:
        assert client.get(f"/api/v1/auth/oauth/{provider}/authorize").status_code == 403
        assert client.get(f"/api/v1/auth/oauth/{provider}/callback").status_code == 403
    session = login(client, "admin@test.com", "Admin2028")
    assert session["user"]["role"] == "admin"
    headers = {"Authorization": "Bearer " + session["access_token"]}
    assert (
        client.get("/api/v1/admin/config", headers=headers).json()["data"]["auth_password_only"]
        is True
    )
    assert (
        client.put(
            "/api/v1/admin/config", headers=headers, json={"registration_open": True}
        ).status_code
        == 403
    )
    assert (
        client.put(
            "/api/v1/admin/config", headers=headers, json={"site_name": "内测站点"}
        ).status_code
        == 200
    )


def test_beta_still_allows_password_reset(client):
    client.app.state.settings.auth_password_only = True
    # 管理员现有账号可以不属于当前允许自助注册的域名。
    client.app.state.settings.auth_email_domains = "qq.com"
    client.app.state.settings.auth_qq_numeric_only = True
    response = client.post(
        "/api/v1/auth/email-code", json={"email": "admin@test.com", "scene": "reset"}
    )
    assert response.status_code == 200
    code = read_latest_code(client.app.state.settings.mail_directory)
    response = client.post(
        "/api/v1/auth/reset-password",
        json={"email": "admin@test.com", "code": code, "password": "NewAdmin2028"},
    )
    assert response.status_code == 200, response.text
    assert login(client, "admin@test.com", "NewAdmin2028")["user"]["role"] == "admin"


def test_qq_email_registration_password_and_code_login(client):
    settings = client.app.state.settings
    settings.auth_password_only = False
    settings.auth_email_domains = "qq.com"
    ah = {"Authorization": "Bearer " + login(client, "admin@test.com", "Admin2028")["access_token"]}
    client.put("/api/v1/admin/config", headers=ah, json={"registration_open": True})
    synthetic_member(
        client,
        {"email": "qq-code@qq.com", "nickname": "验证码老用户", "password": "Friend2028"},
    )
    email = "qq-new@qq.com"
    sent = client.post("/api/v1/auth/email-code", json={"email": email, "scene": "register"})
    assert sent.status_code == 200, sent.text
    code = read_latest_code(settings.mail_directory)
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password2026",
            "nickname": "QQ新同学",
            "code": code,
            "accepted_terms": True,
            "document_set_id": client.get("/api/v1/legal").json()["data"]["document_set_id"],
        },
    )
    assert registered.status_code == 200, registered.text
    assert registered.json()["data"]["user"]["email"] == email

    login_session = login(client, email, "Password2026")
    assert login_session["user"]["nickname"] == "QQ新同学"

    sent = client.post(
        "/api/v1/auth/email-code", json={"email": "qq-code@qq.com", "scene": "login"}
    )
    assert sent.status_code == 200, sent.text
    code = read_latest_code(settings.mail_directory)
    code_login = client.post(
        "/api/v1/auth/email-login",
        json={
            "email": "qq-code@qq.com",
            "code": code,
            "accepted_terms": True,
            "document_set_id": client.get("/api/v1/legal").json()["data"]["document_set_id"],
        },
    )
    assert code_login.status_code == 200, code_login.text
    assert code_login.json()["data"]["user"]["email"] == "qq-code@qq.com"

    rejected = client.post(
        "/api/v1/auth/email-code", json={"email": "not-qq@example.com", "scene": "login"}
    )
    assert rejected.status_code == 400
    assert "QQ 邮箱" in rejected.text


def test_private_password_email_policy_matches_login_without_registration_changes(client):
    settings = client.app.state.settings
    settings.auth_password_only = True
    for email, numeric, blocked in [
        ("legacy@example.com", True, True),
        ("alias@qq.com", True, True),
        ("alias2@qq.com", False, False),
        ("12345678@qq.com", True, False),
    ]:
        settings.environment = "test"
        settings.auth_qq_numeric_only = numeric
        synthetic_member(client, {"email": email, "nickname": "合成会员", "password": "Member2028"})
        credentials = {"email": email, "password": "Member2028"}
        auth = login(client, email, "Member2028")
        headers = {"Authorization": "Bearer " + auth["access_token"]}
        assert "password_email_policy_blocked" not in auth["user"]
        assert client.get("/api/v1/auth/me", headers=headers).json()["data"]["password_email_policy_blocked"] is False
        settings.environment = "production"  # policy variant of this isolated fixture only
        own = client.get("/api/v1/auth/me", headers=headers).json()["data"]
        assert own["password_email_policy_blocked"] is blocked
        assert own["id"] == auth["user"]["id"]
        assert client.get("/api/v1/config/public").json()["data"]["registration_open"] is False
        assert client.post("/api/v1/auth/login", json=credentials).status_code == (400 if blocked else 200)
