"""AUTH-D04 / AUTH-06。仅合成短信、第三方身份和隔离数据库。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest

from app.infra.services.transient import digest
from app.models import RefreshToken, User, UserAuth
from app.models.account import RegistrationProof
from app.modules.account import legal_text
from app.modules.account.routes import oauth

BASE = "/api/v1/auth/"
CONFIRM = BASE + "channel-register"
PHONE = "13800138000"


def phone(client):
    client.app.state.settings.auth_channels = "email,phone"
    client.app.state.transient.set("phone-code:" + digest(PHONE), digest("123456"), 300)
    return client.post(
        BASE + "phone/verify-code", json={"phone": PHONE, "code": "123456", "accepted_terms": True}
    )


def provider_login(client, monkeypatch, provider, existing=False, redirect=False):
    settings = client.app.state.settings
    settings.auth_channels = "email," + provider
    for k in (
        "qq_app_id",
        "qq_app_secret",
        "wechat_app_id",
        "wechat_app_secret",
        "github_client_id",
        "github_client_secret",
    ):
        setattr(settings, k, "fixture")

    async def profile(*args):
        data = ("51617", "合成用户", "")
        return (
            (*data, "admin@test.com" if existing else "new@example.invalid")
            if provider == "github"
            else data
        )

    monkeypatch.setattr(oauth, "_" + provider + "_profile", profile)
    path = BASE + "oauth/" + provider
    state = client.get(path + "/authorize", params={"accepted_terms": True}).json()["data"]["state"]
    res = client.get(
        path + "/callback",
        params={"code": "fixture", "state": state, "format": "html" if redirect else "json"},
        follow_redirects=False,
    )
    if not redirect:
        return res
    assert res.is_redirect and "refresh" not in res.headers.get("set-cookie", "")
    ticket = parse_qs(urlsplit(res.headers["location"]).query)["oauth_ticket"][0]
    result = client.post(BASE + "oauth/exchange", json={"ticket": ticket})
    assert client.post(BASE + "oauth/exchange", json={"ticket": ticket}).status_code == 400
    return result


def unregistered(client, res, provider):
    assert res.status_code == 200
    data = res.json()["data"]
    with client.app.state.session_factory() as db:
        assert db.query(User).count() == 1
        assert db.query(UserAuth).count() == db.query(RefreshToken).count() == 0
    assert set(data) == {"intent", "provider", "registration_required", "legal_version"}
    assert data["provider"] == provider and data["registration_required"]
    assert "refresh" not in res.headers.get("set-cookie", "")
    return {
        "intent": data["intent"],
        "confirmed": True,
        "accepted_terms": True,
        "legal_version": data["legal_version"],
    }


@pytest.mark.parametrize("provider", ["phone", "wechat", "qq", "github"])
def test_channel_consent(client, monkeypatch, provider):
    def verify(redirect=False):
        return (
            phone(client)
            if provider == "phone"
            else provider_login(client, monkeypatch, provider, redirect=redirect)
        )

    payload = unregistered(client, verify(provider == "qq"), provider)
    for x in (
        {"confirmed": False},
        {"accepted_terms": False},
        {"confirmed": "true"},
        {"provider": "qq"},
        {"email": "admin@test.com"},
        {"legal_version": "old"},
    ):
        assert 400 <= client.post(CONFIRM, json=payload | x).status_code < 500
    with ThreadPoolExecutor(2) as pool:
        out = list(pool.map(lambda _: client.post(CONFIRM, json=payload), range(2)))
    assert all(r.is_success and "set-cookie" not in r.headers for r in out)
    assert out[0].json()["data"] == out[1].json()["data"]
    receipt = out[0].json()["data"]
    assert receipt["registered"] and "access_token" not in receipt
    with client.app.state.session_factory() as db:
        assert db.query(User).count() == 2 and db.query(RefreshToken).count() == 0
        assert db.query(UserAuth).one().user_id == receipt["user_id"]
        proof = db.query(RegistrationProof).one()
        assert proof.confirmed_at and proof.legal_version == legal_text.LEGAL_VERSION
        assert proof.user_id == receipt["user_id"]
    again = verify().json()["data"]
    assert again["access_token"] and again["user"]["id"] == receipt["user_id"]


def test_no_implicit_link(client, monkeypatch):
    res = provider_login(client, monkeypatch, "github", existing=True)
    assert res.status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(UserAuth).count() == db.query(RefreshToken).count() == 0


def test_channel_expiry_policy_and_rollback(client, monkeypatch):
    payload = unregistered(client, phone(client), "phone")
    settings = client.app.state.settings
    settings.auth_channels = "email"
    assert client.post(CONFIRM, json=payload).status_code == 403
    settings.auth_channels = "email,phone"
    with monkeypatch.context() as patch:
        patch.setattr(legal_text, "LEGAL_VERSION", "changed")
        assert client.post(CONFIRM, json=payload).status_code == 409
        assert client.post(CONFIRM, json=payload | {"legal_version": "changed"}).status_code == 409
    with monkeypatch.context() as patch:
        original = oauth.clock
        patch.setattr(oauth, "clock", lambda req: original(req) + timedelta(minutes=6))
        assert client.post(CONFIRM, json=payload).status_code == 400

    def fail(*args, **kwargs):
        raise RuntimeError("audit offline")

    with monkeypatch.context() as patch:
        patch.setattr(oauth, "audit", fail)
        with pytest.raises(RuntimeError, match="audit offline"):
            client.post(CONFIRM, json=payload)
    with client.app.state.session_factory() as db:
        assert db.query(User).count() == 1 and db.query(UserAuth).count() == 0
        assert not db.query(RegistrationProof).one().confirmed_at
    assert client.post(CONFIRM, json=payload).is_success


def test_external_identity_reset_does_not_enable_local_password(client, monkeypatch):
    login = provider_login(client, monkeypatch, "github")
    payload = unregistered(client, login, "github")
    uid = client.post(CONFIRM, json=payload).json()["data"]["user_id"]
    email = "new@example.invalid"
    res = client.post(BASE + "email-code", json={"scene": "reset", "email": email})
    assert res.status_code == 200
    store = client.app.state.transient
    key = "reset-code:" + digest(email)
    assert store.get(key) is None
    # 即使登录方式改变前已有验证码，也不能在无本地密码账号上静默启用。
    store.set(key, digest(f"{uid}:0:123456"), 300)
    result = client.post(
        BASE + "reset-password", json={"email": email, "code": "123456", "password": "NewOnly2028"}
    )
    assert result.status_code == 400
    with client.app.state.session_factory() as db:
        assert db.get(User, uid).password_hash == "!"


def test_legacy_exchange_rechecks_link(client, monkeypatch):
    # 模拟旧绑定。回调后、换票前解绑，原票不得登录或回传个人资料。
    with client.app.state.session_factory.begin() as db:
        db.add(UserAuth(user_id=1, provider="qq", provider_uid="51617"))

    async def profile(*args):
        return "51617", "旧账号", ""

    monkeypatch.setattr(oauth, "_qq_profile", profile)
    settings = client.app.state.settings
    settings.auth_channels = "email,qq"
    settings.qq_app_id = settings.qq_app_secret = "test"

    def ticket():
        path = BASE + "oauth/qq"
        state = client.get(path + "/authorize").json()["data"]["state"]
        result = client.get(
            path + "/callback", params={"code": "fixture", "state": state}, follow_redirects=False
        )
        assert result.is_redirect
        return {"ticket": parse_qs(urlsplit(result.headers["location"]).query)["oauth_ticket"][0]}

    first = ticket()
    with client.app.state.session_factory.begin() as db:
        db.delete(db.query(UserAuth).one())
    path = BASE + "oauth/exchange"
    result = client.post(path, json=first)
    assert result.status_code == 403 and "access_token" not in result.text
    with client.app.state.session_factory.begin() as db:
        assert db.query(RefreshToken).count() == 0
        db.add(UserAuth(user_id=1, provider="qq", provider_uid="51617"))
    second = ticket()
    assert client.post(path, json=second).json()["data"]["user"]["id"] == 1
    assert client.post(path, json=second).status_code == 400


def test_profile_phone_is_not_a_login_binding(client):
    """旧资料或已撤销绑定仅余号码，必须先用既有身份再次核验。"""
    from app.tests.test_sync import headers

    with client.app.state.session_factory.begin() as db:
        db.get(User, 1).phone = PHONE
    result = phone(client)
    assert result.status_code == 409
    assert "access_token" not in result.text and "refresh" not in result.headers.get(
        "set-cookie", ""
    )
    with client.app.state.session_factory() as db:
        assert db.query(UserAuth).count() == db.query(RefreshToken).count() == 0
        assert db.query(RegistrationProof).count() == 0
    logged_in = headers(client)
    client.app.state.transient.set("bind-phone:1:" + digest(PHONE), digest("123456"), 300)
    assert client.put(
        "/api/v1/users/me/phone", headers=logged_in, json={"phone": PHONE, "code": "123456"}
    ).is_success
    assert phone(client).json()["data"]["user"]["id"] == 1
    with client.app.state.session_factory.begin() as db:
        db.delete(db.query(UserAuth).one())
    assert phone(client).status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(UserAuth).count() == 0
