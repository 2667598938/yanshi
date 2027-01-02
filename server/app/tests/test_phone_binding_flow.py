"""T57: exercise the real login/binding routes, with an in-memory SMS transport."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import Audit, RefreshToken, TransientState, User, UserAuth
from app.tests.conftest import login
from app.tests.test_admin import ADMIN, h, make_member

PHONE = "13800000001"
OTHER = "13800000002"
LOGIN = "/api/v1/auth/phone"
BIND = "/api/v1/users/me/phone"


@pytest.fixture
def sms(client, monkeypatch):
    cfg = client.app.state.settings
    cfg.auth_channels = "email,phone"
    cfg.sms_provider = "tencent"
    cfg.sms_secret_id = "test-id"
    cfg.sms_secret_key = "test-secret"
    cfg.sms_sdk_app_id = "test-app"
    cfg.sms_sign_name = "测试"
    cfg.sms_template_id = "test-template"
    sent = []
    now = time.time()
    monkeypatch.setattr("app.services.persistent_transient.time", SimpleNamespace(time=lambda: now))

    def deliver(url, *, content, headers, timeout, trust_env):
        assert url == "https://sms.tencentcloudapi.com/" and not trust_env
        payload = json.loads(content)
        (number,) = payload["PhoneNumberSet"]
        (code,) = payload["TemplateParamSet"]
        sent.append((number, code))
        status = {"Code": "Ok", "PhoneNumber": number}
        return httpx.Response(200, json={"Response": {"SendStatusSet": [status]}})

    monkeypatch.setattr("app.services.sms.httpx.post", deliver)
    codes = iter([111111, 222222, 333333, 444444, 555555])
    monkeypatch.setattr("app.routers.oauth.secrets.randbelow", lambda n: next(codes))

    def send(phone=PHONE, *, headers=None):
        nonlocal now
        now += 61
        endpoint = BIND if headers else LOGIN
        before = len(sent)
        res = client.post(endpoint + "/send-code", headers=headers, json={"phone": phone})
        assert res.status_code == 200 and res.json()["data"] == {"sent": True}
        assert len(sent) == before + 1 and sent[-1][0] == "+86" + phone
        return {"phone": phone, "code": sent[-1][1]}

    return send


def verify(client, credentials):
    return client.post(LOGIN + "/verify-code", json={**credentials, "accepted_terms": True})


def test_login_rate_limit_and_attempts(client, sms):
    login_code = sms()
    assert client.post(LOGIN + "/send-code", json={"phone": PHONE}).status_code == 429
    for _ in range(5):
        assert verify(client, {"phone": PHONE, "code": "000000"}).status_code == 400
    assert verify(client, login_code).status_code == 400


def test_version_change_between_verification_and_lock_rejects_login(client, sms, monkeypatch):
    uid = verify(client, sms()).json()["data"]["user"]["id"]
    credentials = sms()
    store = client.app.state.transient
    consume = store.verify

    def revoke_after_verification(*args):
        assert consume(*args)
        with client.app.state.session_factory() as db:
            db.get(User, uid).token_version += 1
            db.commit()
        return True

    monkeypatch.setattr(store, "verify", revoke_after_verification)
    result = verify(client, credentials)
    assert result.status_code == 409 and "yanshi_refresh" not in result.cookies
    with client.app.state.session_factory() as db:
        assert len(db.scalars(select(RefreshToken)).all()) == 1


def test_wrong_owner_binding_cannot_authenticate_legacy_phone(client, sms):
    with client.app.state.session_factory() as db:
        db.add(User(email="owner@test.com", nickname="旧账号", password_hash="unused", phone=PHONE))
        db.add(UserAuth(user_id=1, provider="phone", provider_uid=PHONE))
        db.commit()
    assert verify(client, sms()).status_code == 409
    with client.app.state.session_factory() as db:
        assert db.scalar(select(RefreshToken)) is None


def test_login_binding_and_replacement_use_distinct_owners_and_purposes(client, sms):
    admin = h(login(client, **ADMIN)["access_token"])
    make_member(client, admin, "owner@test.com")
    member = login(client, "owner@test.com", "Friend2028")
    owner = h(member["access_token"])
    unbound = sms()
    assert client.put(BIND, headers=owner, json=unbound).status_code == 400
    bind = sms(headers=owner)
    assert client.put(BIND, headers=admin, json=bind).status_code == 400
    assert verify(client, bind).status_code == 400
    assert client.put(BIND, headers=owner, json=bind).status_code == 200
    assert client.put(BIND, headers=owner, json=bind).status_code == 400
    assert verify(client, unbound).status_code == 400
    conflict = sms(headers=admin)
    assert client.put(BIND, headers=admin, json=conflict).status_code == 409
    result = verify(client, sms())
    assert result.status_code == 200
    assert result.json()["data"]["user"]["id"] == member["user"]["id"]


def test_changing_number_revokes_old_login_code_and_releases_number(client, sms):
    signed_up = verify(client, sms()).json()["data"]
    assert PHONE not in signed_up["user"]["email"]
    headers = h(signed_up["access_token"])
    stale = sms()
    replacement = sms(OTHER, headers=headers)
    assert client.put(BIND, headers=headers, json=replacement).status_code == 200
    assert verify(client, stale).status_code == 400
    fresh = sms(OTHER)
    assert verify(client, fresh).json()["data"]["user"]["id"] == signed_up["user"]["id"]
    assert verify(client, fresh).status_code == 400
    assert verify(client, sms()).json()["data"]["user"]["id"] != signed_up["user"]["id"]


@pytest.mark.parametrize("status", ["banned", "deleted"])
def test_inactive_legacy_phone_cannot_gain_a_binding_or_session(client, sms, status):
    with client.app.state.session_factory() as db:
        db.add(
            User(
                email="legacy@test.com",
                nickname="旧账号",
                password_hash="unused",
                phone=PHONE,
                status=status,
            )
        )
        db.commit()
    result = verify(client, sms())
    assert result.status_code == 403 and "yanshi_refresh" not in result.cookies
    with client.app.state.session_factory() as db:
        assert db.scalar(select(UserAuth)) is None
        assert db.scalar(select(RefreshToken)) is None


def test_wrong_recipient_or_malformed_receipt_never_enables_login(client, sms, monkeypatch):
    for number, receipt in [
        (PHONE, [{"Code": "Ok", "PhoneNumber": "+86" + OTHER}]),
        (OTHER, {"bad": "data"}),
    ]:
        response = httpx.Response(200, json={"Response": {"SendStatusSet": receipt}})
        monkeypatch.setattr(
            "app.services.sms.httpx.post", lambda *a, _response=response, **kw: _response
        )
        sent = client.post(LOGIN + "/send-code", json={"phone": number})
        assert sent.status_code == 502
        assert verify(client, {"phone": number, "code": "111111"}).status_code == 400


def test_incomplete_provider_settings_and_console_fail_closed(client, sms, capsys):
    cfg = client.app.state.settings
    cfg.sms_region = " "
    assert "phone" not in cfg.enabled_auth_channels
    for env in ("production", "staging"):
        cfg.sms_provider, cfg.environment = "console", env
        assert client.post(LOGIN + "/send-code", json={"phone": PHONE}).status_code == 403
    assert PHONE not in capsys.readouterr().out


def binding_state(client):
    with client.app.state.session_factory() as db:
        return (
            list(db.execute(select(User.id, User.phone).order_by(User.id))),
            list(
                db.execute(
                    select(UserAuth.user_id, UserAuth.provider_uid)
                    .where(UserAuth.provider == "phone")
                    .order_by(UserAuth.user_id)
                )
            ),
            list(
                db.execute(
                    select(RefreshToken.id, RefreshToken.revoked_at).order_by(RefreshToken.id)
                )
            ),
            list(
                db.scalars(
                    select(Audit.id).where(Audit.action == "user.bind_phone").order_by(Audit.id)
                )
            ),
        )


@pytest.mark.parametrize(
    "extra", [{}, {"PhoneNumber": ""}, {"PhoneNumber": None}, {"PhoneNumber": "+86" + OTHER}]
)
def test_incomplete_receipt_creates_no_challenge_for_either_purpose(
    client, sms, monkeypatch, extra
):
    headers = h(login(client, **ADMIN)["access_token"])
    before = binding_state(client)
    receipt = {"Response": {"SendStatusSet": [{"Code": "Ok", **extra}]}}
    monkeypatch.setattr(
        "app.services.sms.httpx.post", lambda *a, **kw: httpx.Response(200, json=receipt)
    )
    for endpoint, auth in [(LOGIN, None), (BIND, headers)]:
        sent = client.post(endpoint + "/send-code", headers=auth, json={"phone": PHONE})
        assert sent.status_code == 502
    with client.app.state.session_factory() as db:
        from app.services.sms import login_code_key

        assert db.get(TransientState, login_code_key(PHONE)) is None
        assert (
            db.scalar(
                select(TransientState).where(TransientState.state_key.startswith("bind-phone:"))
            )
            is None
        )
    assert verify(client, {"phone": PHONE, "code": "111111"}).status_code == 400
    assert (
        client.put(BIND, headers=headers, json={"phone": PHONE, "code": "222222"}).status_code
        == 400
    )
    assert binding_state(client) == before


def test_replacement_invalidates_other_outstanding_binding_codes_even_after_return(client, sms):
    headers = h(login(client, **ADMIN)["access_token"])
    first = sms(headers=headers)
    assert client.put(BIND, headers=headers, json=first).status_code == 200
    change = sms(OTHER, headers=headers)
    stale = sms("13800000003", headers=headers)
    assert client.put(BIND, headers=headers, json=change).status_code == 200
    before = binding_state(client)
    assert client.put(BIND, headers=headers, json=stale).status_code == 400
    assert binding_state(client) == before
    assert client.put(BIND, headers=headers, json=sms(headers=headers)).status_code == 200
    before = binding_state(client)
    assert client.put(BIND, headers=headers, json=stale).status_code == 400
    assert binding_state(client) == before


@pytest.mark.parametrize("action", ["password_reset", "logout", "another_session"])
def test_binding_challenge_cannot_cross_login_contexts(client, sms, action):
    admin = h(login(client, **ADMIN)["access_token"])
    email = "binding@test.com"
    member = make_member(client, admin, email)
    password = "Friend2028"
    original = h(login(client, email, password)["access_token"])
    challenge = sms(headers=original)
    if action == "password_reset":
        password = "Changed2028"
        assert (
            client.post(
                f"/api/v1/admin/members/{member['id']}/reset-password",
                headers=admin,
                json={"new_password": password},
            ).status_code
            == 200
        )
    elif action == "logout":
        assert client.post("/api/v1/auth/logout", headers=original).is_success
    fresh = h(login(client, email, password)["access_token"])
    before = binding_state(client)
    assert client.put(BIND, headers=fresh, json=challenge).status_code == 400
    assert binding_state(client) == before
    if action == "another_session":
        assert client.put(BIND, headers=original, json=challenge).status_code == 200


def test_competing_bindings_recheck_initial_phone_under_lock(client, sms, monkeypatch):
    owners = [h(login(client, **ADMIN)["access_token"]) for _ in range(2)]
    codes = [
        sms(phone, headers=headers) for phone, headers in zip([PHONE, OTHER], owners, strict=True)
    ]
    before = binding_state(client)
    barrier = Barrier(2, timeout=15)
    store = client.app.state.transient
    consume = store.verify

    def verified(*args):
        assert consume(*args)
        barrier.wait()
        return True

    def bind(i):
        with TestClient(client.app) as other:
            return other.put(BIND, headers=owners[i], json=codes[i]).status_code

    monkeypatch.setattr(store, "verify", verified)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(bind, range(2)))
    assert sorted(results) == [200, 409]
    winner = codes[results.index(200)]["phone"]
    users, bindings, tokens, audits = binding_state(client)
    assert users == bindings == [(1, winner)]
    assert tokens == before[2] and len(audits) == len(before[3]) + 1


@pytest.mark.parametrize("change", ["version", "logout"])
def test_revocation_between_binding_verification_and_lock(client, sms, monkeypatch, change):
    owner = h(login(client, **ADMIN)["access_token"])
    code = sms(headers=owner)
    store = client.app.state.transient
    consume = store.verify
    after_revocation = []

    def revoke(*args):
        assert consume(*args)
        if change == "version":
            with client.app.state.session_factory() as db:
                db.get(User, 1).token_version += 1
                db.commit()
        else:
            with TestClient(client.app) as other:
                assert other.post("/api/v1/auth/logout", headers=owner).is_success
        after_revocation.append(binding_state(client))
        return True

    monkeypatch.setattr(store, "verify", revoke)
    assert client.put(BIND, headers=owner, json=code).status_code == 401
    assert binding_state(client) == after_revocation[0]
