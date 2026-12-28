"""历史地址、已验证注册和在途撤销必须分别处理。"""

import pytest
from sqlalchemy import delete

from app.infra.services.transient import digest
from app.models import TransientState, User
from app.models.account import RegistrationProof
from app.modules.account.routes import auth, recovery
from app.tests.test_identity_consent import EMAIL, REGISTER, code_for, pending
from app.tests.test_owner_recovery import REQUESTS, RESET, setup

CODE = "/api/v1/auth/email-code"
LOGIN = "/api/v1/auth/email-login"


def clear_limit(client):
    client.app.state.transient.consume("email-minute:" + digest(EMAIL))


def test_missing_proof_never_sends_login_or_reset(client, monkeypatch):
    member, owner, body = setup(client)
    uid = body["user_id"]
    with client.app.state.session_factory() as db:
        db.execute(delete(RegistrationProof).where(RegistrationProof.user_id == uid))
        db.commit()
    mails = []
    monkeypatch.setattr(auth, "deliver", lambda *args: mails.append(args))
    for scene in ("login", "reset"):
        clear_limit(client)
        result = client.post(CODE, json={"email": EMAIL, "scene": scene})
        assert result.json()["data"] == {"sent": True}
    assert not mails
    path = f"{REQUESTS}/eligibility/{uid}"
    assert client.get(path, headers=member).status_code == 403
    response = client.get(path, headers=owner)
    assert response.json()["data"] == {"channel": "needs_review"}
    assert response.headers["cache-control"] == "no-store"
    assert client.post(REQUESTS, headers=owner, json=body).status_code == 403


def test_codes_do_not_follow_replaced_binding(client):
    uid = client.post(REGISTER, json=pending(client)).json()["data"]["user_id"]
    clear_limit(client)
    login = code_for(client, "login")
    clear_limit(client)
    reset = code_for(client, "reset")
    with client.app.state.session_factory() as db:
        db.query(RegistrationProof).filter_by(user_id=uid).one().intent_hash = digest("replacement")
        db.commit()
    response = client.post(LOGIN, json={"email": EMAIL, "accepted_terms": True, "code": login})
    assert response.status_code == 400 and "set-cookie" not in response.headers
    assert (
        client.post(
            RESET, json={"email": EMAIL, "password": "NewSecret2028", "code": reset}
        ).status_code
        == 400
    )


def test_owner_logout_before_send_cancels_queued_ticket(client, monkeypatch):
    _, owner, body = setup(client)
    event = recovery.event

    def logout(db, request, ticket):
        event(db, request, ticket)
        if ticket.status == "queued":
            db.execute(
                delete(TransientState).where(
                    TransientState.state_key == recovery.session_key(request)
                )
            )

    sent = []
    monkeypatch.setattr(recovery, "event", logout)
    monkeypatch.setattr(recovery, "deliver", lambda *args: sent.append(args))
    result = client.post(REQUESTS, headers=owner, json=body)
    assert not sent
    assert result.json()["data"]["status"] == "revoked"


def test_provider_only_cannot_receive_owner_ticket(client):
    _, owner, body = setup(client)
    uid = body["user_id"]
    with client.app.state.session_factory() as db:
        db.get(User, uid).password_hash = "!"
        db.commit()
    assert client.post(REQUESTS, headers=owner, json=body).status_code == 403
    result = client.get(f"{REQUESTS}/eligibility/{uid}", headers=owner)
    assert result.json()["data"] == {"channel": "original_provider"}


def replace_confirmation(client, uid):
    with client.app.state.session_factory.begin() as db:
        proof = db.query(RegistrationProof).filter_by(user_id=uid).one()
        proof.intent_hash = digest("same email, different confirmation")


def test_replaced_confirmation_during_delivery_revokes_ticket(client, monkeypatch):
    _, owner, body = setup(client)
    monkeypatch.setattr(
        recovery, "deliver", lambda *_: replace_confirmation(client, body["user_id"])
    )
    response = client.post(REQUESTS, headers=owner, json=body)
    assert response.json()["data"]["status"] == "revoked"


def test_replaced_confirmation_after_delivery_rejects_ticket(client):
    from app.tests.test_owner_recovery import issue

    member, owner, body = setup(client)
    _, payload = issue(client, owner, body)
    replace_confirmation(client, body["user_id"])
    assert client.post(RESET, json=payload).status_code == 400
    assert client.get("/api/v1/auth/me", headers=member).is_success


def test_owner_policy_rotation_cannot_revoke_live_ticket(client, monkeypatch):
    from app.tests.test_owner_recovery import issue
    from app.tests.test_refund_authority import rotate

    _, owner, body = setup(client)
    path, payload = issue(client, owner, body)
    original = recovery.begin_development_transaction

    def rotate_after_authorization(db):
        rotate(client)
        original(db)

    with monkeypatch.context() as patch:
        patch.setattr(recovery, "begin_development_transaction", rotate_after_authorization)
        response = client.post(path + "/revoke", headers=owner)
    assert response.status_code == 403
    assert client.post(RESET, json=payload).is_success


@pytest.mark.parametrize("field", ["legal_version", "intent_hash", "expires_at", "extended"])
def test_incomplete_confirmation_cannot_authorize_recovery(client, monkeypatch, field):
    from datetime import timedelta

    _, owner, body = setup(client)
    uid = body["user_id"]
    factory = client.app.state.session_factory
    mails = []
    monkeypatch.setattr(auth, "deliver", lambda *args: mails.append(args))
    with factory() as db:
        proof = db.query(RegistrationProof).filter_by(user_id=uid).one()
        original = dict(
            legal_version=proof.legal_version,
            intent_hash=proof.intent_hash,
            expires_at=proof.expires_at,
        )
        confirmed = proof.confirmed_at
    fault = {
        "legal_version": {"legal_version": "  "},
        "intent_hash": {"intent_hash": "invalid"},
        "expires_at": {"expires_at": confirmed},
        "extended": {"expires_at": confirmed + timedelta(seconds=301)},
    }[field]
    with factory.begin() as db:
        db.query(RegistrationProof).filter_by(user_id=uid).update(original | fault)
    for scene in ("login", "reset"):
        clear_limit(client)
        result = client.post(CODE, json={"email": EMAIL, "scene": scene})
        assert result.json()["data"] == {"sent": True}
    assert len(mails) == 0
    path = f"{REQUESTS}/eligibility/{uid}"
    assert client.get(path, headers=owner).json()["data"]["channel"] == "needs_review"
    assert client.post(REQUESTS, headers=owner, json=body).status_code == 403
    # 注册确认后短期意向过期，不影响已完成确认的有效性。
    with factory.begin() as db:
        db.query(RegistrationProof).filter_by(user_id=uid).update(
            original | {"expires_at": confirmed + timedelta(microseconds=1)}
        )
    assert client.get(path, headers=owner).json()["data"]["channel"] == "verified_email"


def test_bound_codes_reject_changed_legal_record(client):
    uid = client.post(REGISTER, json=pending(client)).json()["data"]["user_id"]
    clear_limit(client)
    login = code_for(client, "login")
    clear_limit(client)
    reset = code_for(client, "reset")
    with client.app.state.session_factory.begin() as db:
        db.query(RegistrationProof).filter_by(user_id=uid).one().legal_version = "changed"
    response = client.post(LOGIN, json={"email": EMAIL, "accepted_terms": True, "code": login})
    assert response.status_code == 400 and "set-cookie" not in response.headers
    assert (
        client.post(
            RESET, json={"email": EMAIL, "password": "NewSecret2028", "code": reset}
        ).status_code
        == 400
    )


@pytest.mark.parametrize("scene", ["register", "login", "reset"])
def test_failed_delivery_never_activates_code(client, monkeypatch, scene):
    from app.errors import ApiError

    if scene == "reset":
        assert client.post(REGISTER, json=pending(client)).is_success
        clear_limit(client)
    store = client.app.state.transient
    key = f"{scene}-code:" + digest(EMAIL)
    during = []

    def failure(*_):
        during.append(store.get(key))
        raise ApiError(502, 50201, "合成投递失败")

    monkeypatch.setattr(auth, "deliver", failure)
    result = client.post(CODE, json={"email": EMAIL, "scene": scene})
    assert result.status_code == 502
    assert store.get(key) is None
    assert len(during) == 1 and during[0].startswith("pending:")


def test_binding_revoked_in_flight_cannot_reactivate(client, monkeypatch):
    uid = client.post(REGISTER, json=pending(client)).json()["data"]["user_id"]
    clear_limit(client)
    factory = client.app.state.session_factory

    def revoke(*args):
        with factory.begin() as db:
            db.get(User, uid).status = "disabled"

    monkeypatch.setattr(auth, "deliver", revoke)
    response = client.post(CODE, json={"email": EMAIL, "scene": "login"})
    assert response.json()["data"] == {"sent": True}
    assert client.app.state.transient.get("login-code:" + digest(EMAIL)) is None


def test_late_delivery_cannot_replace_newer_login_code(client, monkeypatch):
    import re

    sent = []

    def delayed(*args):
        sent.append(re.search(r"[0-9]{6}", args[-1])[0])
        if len(sent) == 1:
            clear_limit(client)
            assert client.post(CODE, json={"email": EMAIL, "scene": "login"}).is_success

    monkeypatch.setattr(auth, "deliver", delayed)
    assert client.post(CODE, json={"email": EMAIL, "scene": "login"}).is_success
    response = client.post(LOGIN, json={"email": EMAIL, "accepted_terms": True, "code": sent[1]})
    assert response.json()["data"]["registration_required"]


def test_login_code_only_usable_after_delivery_returns(client, monkeypatch):
    import re

    payload = {"email": EMAIL, "accepted_terms": True}
    attempts = []

    def delayed(*args):
        payload["code"] = re.search(r"[0-9]{6}", args[-1])[0]
        attempts.append(client.post(LOGIN, json=payload))

    monkeypatch.setattr(auth, "deliver", delayed)
    assert client.post(CODE, json={"email": EMAIL, "scene": "login"}).is_success
    assert attempts[0].status_code == 400 and "set-cookie" not in attempts[0].headers
    assert client.post(LOGIN, json=payload).json()["data"]["registration_required"]
    assert client.post(LOGIN, json=payload).status_code == 400


@pytest.mark.parametrize(
    "fault",
    [
        "new_account",
        "reused_id",
        "provisioned_again",
        "wrong_terms",
        "missing_audit",
        "prior_proof",
    ],
)
def test_registration_requires_original_account_and_audit(client, monkeypatch, fault):
    from datetime import timedelta

    from app.models import Audit

    _, owner, body = setup(client)
    uid = body["user_id"]
    with client.app.state.session_factory.begin() as db:
        log = db.query(Audit).filter_by(user_id=uid, action="auth.register").one()
        if fault in ("new_account", "reused_id", "provisioned_again"):
            db.get(User, uid).created_at = log.created_at + timedelta(seconds=1)
            if fault != "new_account":
                # 确认仍在五分钟内，后来的同协议审计不能替前一个账号证明邮箱归属。
                db.add(
                    Audit(
                        user_id=uid,
                        action="auth.register" if fault == "reused_id" else "admin.create_member",
                        detail=log.detail if fault == "reused_id" else EMAIL,
                        created_at=log.created_at + timedelta(seconds=2),
                    )
                )
        elif fault == "prior_proof":
            proof = db.query(RegistrationProof).filter_by(user_id=uid).one()
            proof.confirmed_at -= timedelta(days=365)
            proof.expires_at -= timedelta(days=365)
        elif fault == "wrong_terms":
            log.detail = "legal_version=unrelated"
        else:
            db.delete(log)
    sent = []
    monkeypatch.setattr(auth, "deliver", lambda *args: sent.append(args))
    for scene in ("login", "reset"):
        clear_limit(client)
        assert client.post(CODE, json={"email": EMAIL, "scene": scene}).json()["data"] == {
            "sent": True
        }
    assert not sent
    path = f"{REQUESTS}/eligibility/{uid}"
    assert client.get(path, headers=owner).json()["data"] == {"channel": "needs_review"}
    assert client.post(REQUESTS, headers=owner, json=body).status_code == 403


def test_recovery_eligibility_rechecks_owner_before_disclosure(client, monkeypatch):
    from app.tests.test_refund_authority import rotate

    _, owner, body = setup(client)
    original = recovery.require_owner
    from fastapi import Depends, Request

    from app.deps import get_db

    def after_login(request: Request, db=Depends(get_db)):
        result = original(request, db)
        rotate(client)
        return result

    client.app.dependency_overrides[original] = after_login
    result = client.get(f"{REQUESTS}/eligibility/{body['user_id']}", headers=owner)
    assert result.status_code == 403
    assert "channel" not in result.text
