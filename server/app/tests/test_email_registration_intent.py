"""AUTH-D04: authenticate the mailbox first; registering a new identity is a separate choice."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError

from app.models import Audit, Config, RefreshToken, RegistrationConsent, TransientState, User
from app.routers import auth
from app.services.transient import digest

PREFIX = "/api/v1/auth/"
CONFIRM = PREFIX + "email-registration/confirm"
CANCEL = PREFIX + "email-registration/cancel"
EMAIL = "synthetic-first@example.com"


def assert_empty(client):
    with client.app.state.session_factory() as db:
        assert not db.scalar(select(User.id).where(User.email == EMAIL))
        assert not db.scalar(select(RegistrationConsent.user_id))
        assert not db.scalar(select(RefreshToken.user_id))


def pending(client):
    body = {
        "email": EMAIL,
        "code": "821739",
        "document_set_id": client.get("/api/v1/legal").json()["data"]["document_set_id"],
        "accepted_terms": True,
        "nickname": "合成昵称",
    }
    client.app.state.transient.set("login-code:" + digest(EMAIL), digest(body["code"]), 300)
    res = client.post(PREFIX + "email-login", json=body)
    assert res.status_code == 409 and res.json()["code"] == 40973
    assert "set-cookie" not in res.headers and "no-store" in res.headers["cache-control"]
    data = res.json()["data"]
    assert set(data) == {"intent_ticket", "expires_in"} and data["expires_in"] == 300
    assert client.post(PREFIX + "email-login", json=body).status_code == 400
    assert_empty(client)
    return {
        "email": EMAIL,
        "intent_ticket": data["intent_ticket"],
        "confirm_registration": True,
        "accepted_terms": True,
        "document_set_id": body["document_set_id"],
        "remember": False,
    }


def test_no_existence_disclosure_before_verified_code(client):
    for email in (EMAIL, "admin@test.com"):
        response = client.post(PREFIX + "email-login", json={"email": email, "code": "851239"})
        assert response.status_code == 400
        assert response.json()["message"] == "验证码错误或过期"
        assert response.json()["data"] is None
    assert_empty(client)


def test_confirmation_must_be_explicit_and_bound(client):
    body = pending(client)
    for key, value, expected in [
        ("email", "other@example.com", 409),
        ("intent_ticket", "A" * 43, 409),
        ("intent_ticket", "wrong", 400),
        ("confirm_registration", False, 400),
        ("confirm_registration", "true", 400),
        ("accepted_terms", "true", 400),
        ("accepted_terms", False, 400),
        ("document_set_id", "0" * 64, 409),
    ]:
        result = client.post(CONFIRM, json={**body, key: value})
        assert result.status_code == expected and "set-cookie" not in result.headers
        assert body["intent_ticket"] not in result.text
    assert_empty(client)


@pytest.mark.parametrize("action", ["cancel", "expire", "edition", "capacity", "closed", "password"])
def test_abandon_or_policy_changes_do_not_create(client, monkeypatch, action):
    body = pending(client)
    settings = client.app.state.settings
    if action == "cancel":
        ticket = {k: body[k] for k in ("email", "intent_ticket")}
        assert client.post(CANCEL, json=ticket).json()["data"]["cancelled"] is True
    if action == "expire":
        with client.app.state.session_factory() as db:
            row = db.get(TransientState, auth.intent_key(body["intent_ticket"]))
            assert body["intent_ticket"] not in row.state_key + row.value_cipher
            assert EMAIL not in row.value_cipher
            row.expires_at = 0
            db.commit()
    if action == "edition":
        new_policy = {**auth.legal_manifest(), "document_set_id": "f" * 64}
        monkeypatch.setattr(auth, "legal_manifest", lambda: new_policy)
        assert client.post(CONFIRM, json=body).json()["code"] == 40972
        body["document_set_id"] = new_policy["document_set_id"]
    if action == "closed":
        with client.app.state.session_factory() as db:
            db.get(Config, "registration_open").config_value = "false"
            db.commit()
    if action == "capacity":
        settings.account_max_users = 1
    if action == "password":
        settings.auth_password_only = True
    result = client.post(CONFIRM, json=body)
    assert "set-cookie" not in result.headers
    assert result.status_code == (403 if action in {"closed", "capacity", "password"} else 409)
    assert_empty(client)


def test_simultaneous_confirms_issue_one_session_and_return_same_receipt(client):
    body = pending(client)

    def submit(_):
        http = TestClient(client.app)
        try:
            return http.post(CONFIRM, json=body)
        finally:
            http.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, replay = sorted(pool.map(submit, range(2)), key=lambda r: r.status_code)
    assert first.status_code == 200 and "max-age" not in first.headers["set-cookie"].lower()
    data = first.json()["data"]
    assert data["registered"] and data["user"]["nickname"] == "合成昵称"
    assert replay.status_code == 409 and replay.json()["code"] == 40974
    assert replay.json()["data"] == {"receipt": data["receipt"]}
    assert "set-cookie" not in replay.headers
    with client.app.state.session_factory() as db:
        uid = data["user"]["id"]
        assert db.scalars(select(User.id).where(User.email == EMAIL)).all() == [uid]
        assert db.scalars(select(RefreshToken.user_id)).all() == [uid]
        assert db.scalars(select(RegistrationConsent.user_id)).all() == [uid] * 3
        logs = db.scalars(select(Audit.detail).where(Audit.user_id == uid)).all()
        assert logs == ["register receipt_sha256=" + digest(data["receipt"])]


def test_another_registration_does_not_grant_session_for_stale_intent(client):
    first = pending(client)
    second = pending(client)
    assert client.post(CONFIRM, json=second).status_code == 200
    stale = client.post(CONFIRM, json=first)
    assert stale.json()["code"] == 40901 and "set-cookie" not in stale.headers
    assert stale.json()["data"] is None


def test_failed_session_rolls_back_registration_consent_and_intent(client):
    body = pending(client)

    def reject(*_):
        raise SQLAlchemyError("synthetic failure")

    event.listen(RefreshToken, "before_insert", reject)
    try:
        with pytest.raises(SQLAlchemyError):
            client.post(CONFIRM, json=body)
    finally:
        event.remove(RefreshToken, "before_insert", reject)
    assert_empty(client)
    assert client.post(CONFIRM, json=body).status_code == 200


def test_domain_is_checked_again_before_registration(client):
    body = pending(client)
    client.app.state.settings.auth_email_domains = "qq.com"
    result = client.post(CONFIRM, json=body)
    assert result.status_code == 400 and "QQ" in result.json()["message"]
    assert_empty(client)


def test_registration_limits_are_shared_with_password_registration(client):
    body = pending(client)
    client.app.state.transient.set("register-ip:testclient", "10", 3600)
    result = client.post(CONFIRM, json=body)
    assert result.status_code == 429
    assert_empty(client)
