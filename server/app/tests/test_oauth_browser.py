from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import RefreshToken, User, UserAuth
from app.routers import oauth

BASE = "/api/v1/auth/oauth"
EXCHANGE = BASE + "/exchange"


@pytest.fixture
def browser(client, monkeypatch):
    settings = client.app.state.settings
    settings.github_client_id = "test-client"
    settings.github_client_secret = "test-secret"
    settings.auth_channels = "email,github"

    async def profile(*args):
        return "12345", "GitHub研友", "", "admin@test.com"

    monkeypatch.setattr(oauth, "_github_profile", profile)

    def callback(code="synthetic"):
        state = client.get(BASE + "/github/authorize?accepted_terms=true").json()["data"]["state"]
        r = client.get(
            BASE + "/github/callback", params={"state": state, "code": code}, follow_redirects=False
        )
        assert r.status_code == 303, r.text
        assert "?" not in r.headers["location"] and r.headers["cache-control"] == "no-store"
        assert "yanshi_refresh" not in r.headers.get("set-cookie", "")
        return r.headers["location"].split("#")[1].split("=")

    return callback


def test_link_requires_existing_password_and_browser(client, browser):
    kind, ticket = browser()
    assert kind == "oauth_link"
    assert client.post(EXCHANGE, json={"ticket": ticket}).status_code == 409
    wrong = {"ticket": browser()[1], "confirm_link": True, "password": "incorrect"}
    assert client.post(EXCHANGE, json=wrong).status_code == 401
    with client.app.state.session_factory() as db:
        assert not db.scalar(select(UserAuth)) and not db.scalar(select(RefreshToken))
    data = {"ticket": browser()[1], "confirm_link": True, "password": "Admin2028"}
    with TestClient(client.app) as stranger:
        assert stranger.post(EXCHANGE, json=data).status_code == 400
    result = client.post(EXCHANGE, json=data)
    assert result.status_code == 200, result.text
    assert result.json()["data"]["user"]["email"] == "admin@test.com"
    assert "yanshi_refresh" in result.cookies
    with client.app.state.session_factory() as db:
        assert db.scalar(select(UserAuth)).provider_uid == "12345"
    kind, ticket = browser()
    assert kind == "oauth_ticket"
    proof = client.cookies.get("yanshi_oauth_proof")

    def exchange(_):
        with TestClient(client.app) as tab:
            tab.cookies.set("yanshi_oauth_proof", proof)
            return tab.post(EXCHANGE, json={"ticket": ticket}).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(exchange, range(2))) == [200, 400]


def test_unfinished_registration_and_recheck(client, browser, monkeypatch):
    async def profile(*args):
        return "12", "New user", "", "new@test.com"

    monkeypatch.setattr(oauth, "_github_profile", profile)
    assert browser("") == ["oauth_error", "unavailable"]
    kind, ticket = browser()
    assert kind == "oauth_ticket"
    with client.app.state.session_factory() as db:
        assert not db.scalar(select(User).where(User.email == "new@test.com"))
    settings = client.app.state.settings
    settings.auth_channels = "email"
    assert client.post(EXCHANGE, json={"ticket": ticket}).status_code == 403
    settings.auth_channels = "email,github"
    assert client.post(EXCHANGE, json={"ticket": ticket}).status_code == 400
    assert client.post(EXCHANGE, json={"ticket": browser()[1]}).status_code == 200
    ticket = browser()[1]
    with client.app.state.session_factory() as db:
        db.scalar(select(User).where(User.email == "new@test.com")).token_version += 1
        db.commit()
    assert client.post(EXCHANGE, json={"ticket": ticket}).status_code == 409
