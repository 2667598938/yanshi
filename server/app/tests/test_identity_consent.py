"""AUTH-D04 邮箱验证与本人确认分离，AUTH-D09 旧入口不得代设密码。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from app.models import Audit, User
from app.modules.account import legal_text
from app.modules.account.routes import auth
from app.tests.conftest import login, read_latest_code
from app.tests.test_vip_retry import setup_member

EMAIL = "verified@test.invalid"
REGISTER = "/api/v1/auth/register"
PROFILE = {"email": EMAIL, "nickname": "新同学", "password": "Example2028", "accepted_terms": True}


def code_for(client, scene):
    assert client.post("/api/v1/auth/email-code", json={"email": EMAIL, "scene": scene}).is_success
    return read_latest_code(client.app.state.settings.mail_directory)


def pending(client):
    code = code_for(client, "login")
    res = client.post(
        "/api/v1/auth/email-login", json={"email": EMAIL, "code": code, "accepted_terms": True}
    )
    assert res.is_success
    data = res.json()["data"]
    with client.app.state.session_factory() as db:
        assert db.query(User).filter_by(email=EMAIL).count() == 0
    assert set(data) == {"registration_required", "intent", "legal_version"}
    assert data["registration_required"] and "set-cookie" not in res.headers
    return PROFILE | {
        "intent": data["intent"],
        "legal_version": data["legal_version"],
        "confirmed": True,
    }


def test_registration_confirmed_once(client):
    body = pending(client)
    for changes in (
        {"confirmed": False},
        {"accepted_terms": False},
        {"email": "other@test.invalid"},
        {"legal_version": "old"},
        {"confirmed": "true"},
        {"intent": "x" * 43},
    ):
        assert 400 <= client.post(REGISTER, json=body | changes).status_code < 500
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client.post(REGISTER, json=body), range(2)))
    assert all(r.status_code == 200 and "set-cookie" not in r.headers for r in results)
    data = results[0].json()["data"]
    assert set(data) == {"registered", "user_id", "legal_version"}
    assert results[1].json()["data"] == data and data["registered"]
    with client.app.state.session_factory() as db:
        assert db.query(User).filter_by(email=EMAIL).one().id == data["user_id"]
        log = db.query(Audit).filter_by(action="auth.register", user_id=data["user_id"]).one()
        assert data["legal_version"] in log.detail and body["intent"] not in log.detail
    assert login(client, EMAIL, PROFILE["password"])["user"]["id"] == data["user_id"]


def test_version_and_expiry(client, monkeypatch):
    body = pending(client)
    now = auth.clock
    with monkeypatch.context() as patch:
        patch.setattr(legal_text, "LEGAL_VERSION", "new")
        assert client.post(REGISTER, json=body).status_code == 409
        assert client.post(REGISTER, json=body | {"legal_version": "new"}).status_code == 409
    monkeypatch.setattr(auth, "clock", lambda request: now(request) + timedelta(minutes=6))
    assert client.post(REGISTER, json=body).status_code == 400
    with client.app.state.session_factory() as db:
        assert not db.query(User).filter_by(email=EMAIL).count()


def test_atomic_consent(client, monkeypatch):
    body = pending(client)

    def fail(*args, **kwargs):
        raise RuntimeError("audit unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(auth, "audit", fail)
        with pytest.raises(RuntimeError, match="audit unavailable"):
            client.post(REGISTER, json=body)
    with client.app.state.session_factory() as db:
        assert not db.query(User).filter_by(email=EMAIL).count()
    assert client.post(REGISTER, json=body).is_success


def test_explicit_register_version(client):
    body = PROFILE | {"code": code_for(client, "register")}
    assert client.post(REGISTER, json=body).status_code == 409
    assert client.post(REGISTER, json=body | {"legal_version": "old"}).status_code == 409
    assert client.post(REGISTER, json=body | {"legal_version": legal_text.LEGAL_VERSION}).is_success


def test_admin_never_sets_password(client):
    uid, path, admin, _ = setup_member(client)
    with client.app.state.session_factory() as db:
        before = db.get(User, uid)
    assert (
        client.post(
            path + "/reset-password", headers=admin, json={"new_password": "Changed2028"}
        ).status_code
        == 403
    )
    with client.app.state.session_factory() as db:
        after = db.get(User, uid)
        assert (after.password_hash, after.token_version) == (
            before.password_hash,
            before.token_version,
        )
