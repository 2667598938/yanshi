"""登录渠道凭证门控（product-v1 第二批第 3 项）。

修复的缺口：enabled_auth_channels 此前只对 github 按凭证设门，wechat/qq/phone
只看 auth_channels 有没有列名——管理员列了却没配凭证时，前端展示点开就
403 的按钮。新口径：只列出能真正完成一次登录的渠道。

- wechat/qq：须 app id + secret 齐全（OAuth 回调要两件，只配 id 走不完）。
- phone：与 services.sms.send_sms 同判定——腾讯云六项齐全，或未接提供商
  且非生产环境（控制台兜底）；生产环境无提供商不算可用。
- auth_password_only 开启时只剩 email，不受门控影响。
"""

from app.config import Settings


def _channels(client):
    return client.get("/api/v1/config/public").json()["data"]["enabled_auth_channels"]


def test_unconfigured_channels_are_not_advertised(client):
    settings = client.app.state.settings
    settings.auth_password_only = False
    settings.auth_channels = "email,wechat,qq,phone,github"
    # 生产环境下 phone 也没有控制台兜底；四条未配凭证的渠道都不应出现。
    settings.environment = "production"
    assert _channels(client) == ["email"]
    assert client.get("/api/v1/auth/oauth/wechat/authorize").status_code == 403
    assert client.get("/api/v1/auth/oauth/qq/authorize").status_code == 403
    assert client.get("/api/v1/auth/oauth/github/authorize").status_code == 403


def test_wechat_qq_require_id_and_secret(client):
    settings = client.app.state.settings
    settings.auth_password_only = False
    settings.auth_channels = "email,wechat,qq"
    settings.wechat_app_id = "wx-test"
    settings.qq_app_id = "qq-test"
    assert _channels(client) == ["email"]
    assert client.get("/api/v1/auth/oauth/wechat/authorize").status_code == 403
    settings.wechat_app_secret = "wx-secret"
    settings.qq_app_secret = "qq-secret"
    assert _channels(client) == ["email", "wechat", "qq"]


def test_github_still_gated_by_credentials(client):
    settings = client.app.state.settings
    settings.auth_password_only = False
    settings.auth_channels = "email,github"
    settings.github_client_id = "gh-test"
    assert _channels(client) == ["email"]
    settings.github_client_secret = "gh-secret"
    assert _channels(client) == ["email", "github"]


def test_phone_follows_send_sms_availability(client):
    settings = client.app.state.settings
    settings.auth_password_only = False
    settings.auth_channels = "email,phone"
    # 测试环境（非生产）：未接提供商走控制台兜底，算可用（既有行为保留）。
    assert settings.environment != "production"
    assert _channels(client) == ["email", "phone"]
    # 生产环境：无提供商发不出码，不展示。
    settings.environment = "production"
    assert _channels(client) == ["email"]
    # 生产环境：腾讯云六项齐全才可用；缺一项也不行。
    settings.sms_provider = "tencent"
    settings.sms_secret_id = "id"
    settings.sms_secret_key = "secret"
    settings.sms_sdk_app_id = "app"
    settings.sms_sign_name = "研时"
    assert _channels(client) == ["email"]
    settings.sms_template_id = "template"
    assert _channels(client) == ["email", "phone"]
    # 不支持的提供商：任何环境都不可用。
    settings.sms_provider = "bogus"
    assert _channels(client) == ["email"]


def test_password_only_still_overrides_all_channels(client):
    settings = client.app.state.settings
    settings.auth_password_only = True
    settings.auth_channels = "email,wechat,qq,phone,github"
    settings.wechat_app_id = settings.wechat_app_secret = "x"
    settings.qq_app_id = settings.qq_app_secret = "x"
    settings.github_client_id = settings.github_client_secret = "x"
    assert _channels(client) == ["email"]


def test_public_email_login_and_recovery_are_independently_gated(client):
    settings = client.app.state.settings
    settings.auth_password_only = True
    config = client.get("/api/v1/config/public").json()["data"]
    assert config["email_code_available"] is False
    assert config["password_reset_available"] is True

    settings.environment = "production"
    settings.auth_password_only = False
    config = client.get("/api/v1/config/public").json()["data"]
    assert config["email_code_available"] is False
    assert config["password_reset_available"] is False


def test_sms_usable_matches_send_sms():
    base = {"_env_file": None, "environment": "test"}
    assert Settings(**base).sms_usable is True
    prod = {**base, "environment": "production"}
    assert Settings(**prod).sms_usable is False
    assert Settings(**prod, sms_provider="console").sms_usable is False
    assert Settings(**prod, sms_provider="bogus").sms_usable is False
    full = {
        "sms_provider": "tencent",
        "sms_secret_id": "id",
        "sms_secret_key": "secret",
        "sms_sdk_app_id": "app",
        "sms_sign_name": "研时",
        "sms_template_id": "template",
    }
    assert Settings(**prod, **full).sms_usable is True
    partial = dict(full)
    del partial["sms_template_id"]
    assert Settings(**prod, **partial).sms_usable is False


def test_social_code_stays_disabled_when_not_in_public_channels(client):
    settings = client.app.state.settings
    settings.auth_password_only = False
    settings.auth_channels = "email"
    settings.wechat_app_id = settings.wechat_app_secret = "wx-ready"
    settings.qq_app_id = settings.qq_app_secret = "qq-ready"
    settings.github_client_id = settings.github_client_secret = "gh-ready"
    settings.sms_provider = "console"
    assert _channels(client) == ["email"]
    for provider in ("wechat", "qq", "github"):
        assert client.get(f"/api/v1/auth/oauth/{provider}/authorize").status_code == 403


def test_unknown_channel_names_are_filtered():
    # 拼写错误的渠道名不应下发给前端。
    settings = Settings(auth_password_only=False, auth_channels="email,emial,github")
    assert settings.enabled_auth_channels == ["email"]
