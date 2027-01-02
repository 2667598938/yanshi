"""T56: exercise real provider adapters and browser tickets using only synthetic replies."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import RefreshToken, UserAuth

BASE = "/api/v1/auth/oauth"
EXCHANGE = BASE + "/exchange"


@pytest.fixture(params=["wechat", "qq"])
def channel(client, request, monkeypatch):
    provider = request.param
    settings = client.app.state.settings
    settings.auth_channels = f"email,{provider}"
    setattr(settings, f"{provider}_app_id", "test-app")
    setattr(settings, f"{provider}_app_secret", "test-secret")
    replies = {
        "/sns/oauth2/access_token": {
            "access_token": "opaque-token",
            "openid": "wx-id",
            "unionid": "wx-union",
        },
        "/sns/userinfo": {"openid": "wx-id", "unionid": "wx-union", "nickname": "合成微信"},
        "/oauth2.0/token": {"access_token": "opaque-token"},
        "/oauth2.0/me": {"client_id": "test-app", "openid": "qq-id"},
        "/user/get_user_info": {"ret": 0, "nickname": "合成QQ"},
    }
    calls = []

    def reply(req):
        path, args = req.url.path, req.url.params
        calls.append(path)
        if path in ("/sns/oauth2/access_token", "/oauth2.0/token"):
            assert args["code"] == "synthetic" and args["grant_type"] == "authorization_code"
            if provider == "qq":
                assert args["redirect_uri"] == settings.public_origin + BASE + "/qq/callback"
        else:
            assert args["access_token"] == "opaque-token"
        return httpx.Response(200, json=replies[path])

    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(reply), **kw)
    )
    return provider, replies, calls


def authorize(client, provider):
    data = client.get(f"{BASE}/{provider}/authorize?accepted_terms=true").json()["data"]
    url = urlsplit(data["url"])
    args = parse_qs(url.query)
    assert url.scheme == "https"
    assert url.hostname == ("open.weixin.qq.com" if provider == "wechat" else "graph.qq.com")
    assert args["scope"] == ["snsapi_login" if provider == "wechat" else "get_user_info"]
    assert args["state"] == [data["state"]]
    assert args["redirect_uri"] == [
        client.app.state.settings.public_origin + f"{BASE}/{provider}/callback"
    ]
    assert "test-secret" not in data["url"]
    return data["state"]


def callback(client, provider, state):
    return client.get(
        f"{BASE}/{provider}/callback",
        params={"code": "synthetic", "state": state},
        follow_redirects=False,
    )


def test_social_browser_state_and_ticket_are_one_use(client, channel):
    provider, _, calls = channel
    state = authorize(client, provider)
    with TestClient(client.app) as other:
        assert callback(other, provider, state).status_code == 400
        assert callback(client, provider, "x" * 43).status_code == 400
        assert not calls
        redirect = callback(client, provider, state)
        assert redirect.status_code == 303 and "yanshi_refresh" not in redirect.cookies
        assert redirect.headers["cache-control"] == "no-store"
        target = urlsplit(redirect.headers["location"])
        assert target.path == "/login" and not target.query
        ticket = parse_qs(target.fragment)["oauth_ticket"][0]
        assert "opaque-token" not in target.fragment
        assert callback(client, provider, state).status_code == 400
        assert other.post(EXCHANGE, json={"ticket": ticket}).status_code == 400
        assert client.post(EXCHANGE, json={"ticket": "wrong-ticket"}).status_code == 400
        proof = client.cookies.get("yanshi_oauth_proof")
        ok = client.post(EXCHANGE, json={"ticket": ticket})
        assert ok.status_code == 200 and "yanshi_refresh" in ok.cookies
        assert "opaque-token" not in ok.text and "test-secret" not in ok.text
        other.cookies.set("yanshi_oauth_proof", proof, path=EXCHANGE)
        assert other.post(EXCHANGE, json={"ticket": ticket}).status_code == 400
    with client.app.state.session_factory() as db:
        binding = db.scalars(select(UserAuth)).one()
        assert binding.provider == provider
        assert binding.provider_uid == ("wx-union" if provider == "wechat" else "qq-id")
        assert binding.user_id == ok.json()["data"]["user"]["id"]


def test_inconsistent_identity_and_error_payloads_never_issue_tickets(client, channel):
    provider, replies, calls = channel
    if provider == "wechat":
        invalid = [
            ("/sns/oauth2/access_token", {"openid": "  "}, 1),
            ("/sns/userinfo", {"openid": "other-id"}, 2),
            ("/sns/userinfo", {"unionid": "other-union"}, 2),
        ]
    else:
        invalid = [
            ("/oauth2.0/token", {"error": 1001}, 1),
            ("/oauth2.0/me", {"client_id": "other-app"}, 2),
            ("/oauth2.0/me", {"openid": ["id"]}, 2),
            ("/user/get_user_info", {"ret": None}, 3),
            ("/user/get_user_info", {"openid": "other-id"}, 3),
        ]
    for path, fields, count in invalid:
        original = replies[path]
        replies[path] = {**original, **fields}
        calls.clear()
        result = callback(client, provider, authorize(client, provider))
        assert len(calls) == count
        assert result.status_code == 303
        assert urlsplit(result.headers["location"]).fragment == "oauth_error=unavailable"
        assert "yanshi_oauth_proof" not in result.cookies
        replies[path] = original
    with client.app.state.session_factory() as db:
        assert db.scalar(select(UserAuth)) is None
        assert db.scalar(select(RefreshToken)) is None


def test_social_ticket_rechecks_live_configuration(client, channel):
    provider, _, _ = channel
    settings = client.app.state.settings
    result = callback(client, provider, authorize(client, provider))
    ticket = parse_qs(urlsplit(result.headers["location"]).fragment)["oauth_ticket"][0]
    setattr(settings, f"{provider}_app_id", "new-app")
    assert client.post(EXCHANGE, json={"ticket": ticket}).status_code == 409
    setattr(settings, f"{provider}_app_secret", "  ")
    assert (
        provider not in client.get("/api/v1/config/public").json()["data"]["enabled_auth_channels"]
    )
    assert client.get(f"{BASE}/{provider}/authorize").status_code == 403
