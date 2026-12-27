"""AUTH-D08/D09 独立恢复权限、本人邮箱、单次消费、撤销与故障。"""

import base64
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from app.models import Audit, User
from app.modules.account.services.security import hash_password
from app.tests.conftest import login
from app.tests.test_identity_consent import EMAIL, PROFILE, REGISTER, pending

OWNER = "/api/v1/owner/recovery-session"
REQUESTS = "/api/v1/owner/recovery-requests"
RESET = "/api/v1/auth/reset-password"


def setup(client):
    data = client.post(REGISTER, json=pending(client)).json()["data"]
    old = login(client, EMAIL, PROFILE["password"])
    member = {"Authorization": "Bearer " + old["access_token"]}
    settings = client.app.state.settings
    seed = secrets.token_bytes(20)
    settings.owner_subject = "operator"
    settings.owner_password_hash = hash_password("OwnerOnly2028")
    settings.owner_totp_secret = base64.b32encode(seed).decode()
    proof = {"subject": "operator", "password": "OwnerOnly2028"}
    assert client.post(OWNER, json=proof).status_code == 400
    for _ in range(2):
        proof["otp"] = TOTP(seed, 6, SHA1(), 30).generate(int(time.time())).decode()
        result = client.post(OWNER, json=proof)
        if result.is_success:
            break
    assert result.is_success
    assert client.post(OWNER, json=proof).status_code == 403
    owner = {"Authorization": "Bearer " + result.json()["data"]["token"]}
    return (
        member,
        owner,
        {"user_id": data["user_id"], "reason": "user_request", "key": secrets.token_hex(16)},
    )


def issue(client, owner, body):
    response = client.post(REQUESTS, json=body, headers=owner)
    assert response.is_success
    ticket = response.json()["data"]
    assert set(ticket) == {"id", "status", "expires_at"} and ticket["status"] == "sent"
    files = list(client.app.state.settings.mail_directory.glob("*.txt"))
    mails = [f.read_text() for f in files if "恢复凭证" in f.read_text()]
    assert len(mails) == 1 and EMAIL in mails[0]
    credential = re.search("[A-Za-z0-9_-]{43}", mails[0])[0]
    return REQUESTS + "/" + ticket["id"], {
        "email": EMAIL,
        "code": credential,
        "password": "NewOnly2028",
    }


def test_independent_mfa_and_recovery(client, capsys):
    member, owner, body = setup(client)
    assert client.get("/api/v1/auth/me", headers=owner).status_code == 401
    assert client.post(REQUESTS, json=body, headers=member).status_code == 403
    assert (
        client.post(
            REQUESTS, json=body | {"email": "someone@test.invalid"}, headers=owner
        ).status_code
        == 400
    )
    path, payload = issue(client, owner, body)
    assert payload["code"] not in capsys.readouterr().out
    assert issue(client, owner, body)[0] == path
    assert client.get(path, headers=member).status_code == 403
    assert client.post(RESET, json=payload | {"email": "other@test.invalid"}).status_code == 400
    assert client.get("/api/v1/auth/me", headers=member).is_success
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client.post(RESET, json=payload), range(2)))
    assert sorted(r.status_code for r in results) == [200, 400]
    assert all("access_token" not in r.text for r in results)
    assert client.get(path, headers=owner).json()["data"]["status"] == "completed"
    assert client.get("/api/v1/auth/me", headers=member).status_code == 401
    assert login(client, EMAIL, payload["password"])["user"]["id"] == body["user_id"]
    with client.app.state.session_factory() as db:
        assert db.get(User, body["user_id"]).token_version == 1
        assert all(
            payload["code"] not in a.detail and payload["password"] not in a.detail
            for a in db.query(Audit).all()
        )
    assert client.delete(OWNER, headers=owner).is_success
    assert client.get(path, headers=owner).status_code == 403


def test_revoke_and_expire(client, monkeypatch):
    member, owner, body = setup(client)
    path, payload = issue(client, owner, body)
    from app.modules.account.routes import recovery

    now = recovery.clock
    with monkeypatch.context() as patch:
        patch.setattr(recovery, "clock", lambda req: now(req) + timedelta(minutes=20))
        assert client.post(RESET, json=payload).status_code == 400
    assert client.post(path + "/revoke", headers=owner).json()["data"]["status"] == "revoked"
    assert client.post(RESET, json=payload).status_code == 400
    assert client.get("/api/v1/auth/me", headers=member).is_success
    client.app.state.settings.owner_totp_secret = ""
    assert client.get(path, headers=owner).status_code == 403


def test_delivery_failure(client, monkeypatch):
    member, owner, body = setup(client)
    from app.modules.account.routes import recovery

    def fail(*args, **kwargs):
        raise OSError("mail offline")

    monkeypatch.setattr(recovery, "deliver", fail)
    res = client.post(REQUESTS, headers=owner, json=body)
    assert res.json()["data"]["status"] == "failed"
    assert client.get("/api/v1/auth/me", headers=member).is_success


def test_delayed_delivery_cannot_activate_expired_queue(client, monkeypatch):
    from app.models.account import RecoveryRequest
    from app.modules.account.routes import recovery

    _, owner, body = setup(client)
    deliveries = []

    def late(*_):
        deliveries.append(1)
        with client.app.state.session_factory.begin() as db:
            db.query(RecoveryRequest).one().created_at -= timedelta(minutes=2)

    monkeypatch.setattr(recovery, "deliver", late)
    first = client.post(REQUESTS, json=body, headers=owner).json()["data"]
    assert first["status"] == "failed"
    for reply in [
        client.get(REQUESTS + "/" + first["id"], headers=owner),
        client.get(REQUESTS + "/latest/" + str(body["user_id"]), headers=owner),
        client.post(REQUESTS, headers=owner, json=body),
    ]:
        assert reply.json()["data"] == first
    assert deliveries == [1]
    with client.app.state.session_factory() as db:
        assert db.query(Audit).filter_by(action="owner.recovery_failed").count() == 1
        assert db.query(Audit).filter_by(action="owner.recovery_sent").count() == 0


def test_delivery_after_identity_rotation_is_revoked(client, monkeypatch):
    from app.models import Message
    from app.modules.account.routes import recovery

    _, owner, body = setup(client)

    def rotate(*_):
        with client.app.state.session_factory.begin() as db:
            db.get(User, body["user_id"]).token_version += 1

    monkeypatch.setattr(recovery, "deliver", rotate)
    first = client.post(REQUESTS, json=body, headers=owner).json()["data"]
    assert first["status"] == "revoked"
    assert client.post(REQUESTS, json=body, headers=owner).json()["data"] == first
    with client.app.state.session_factory() as db:
        assert (
            db.query(Message).filter_by(user_id=body["user_id"], title="恢复工单已撤销").count()
            == 1
        )
        assert db.query(Audit).filter_by(action="owner.recovery_revoked").count() == 1


def test_policy_rotated_during_delivery_cannot_activate(client, monkeypatch):
    from types import SimpleNamespace

    from app.modules.account.routes import recovery
    from app.modules.account.services.privileged_policy import activate

    _, owner, body = setup(client)
    state = client.app.state
    fresh = state.settings.model_copy(update={"privileged_policy_revision": 2})

    def rotate(*_):
        activate(
            SimpleNamespace(
                settings=fresh, secret=state.secret, session_factory=state.session_factory
            )
        )

    monkeypatch.setattr(recovery, "deliver", rotate)
    result = client.post(REQUESTS, headers=owner, json=body)
    assert result.json()["data"]["status"] == "revoked"
    assert client.post(REQUESTS, headers=owner, json=body).status_code == 403
    with state.session_factory() as db:
        assert db.query(Audit).filter_by(action="owner.recovery_revoked").count() == 1
        assert not db.query(Audit).filter_by(action="owner.recovery_sent").count()


def test_recovery_consumption_requires_current_registration_proof(client):
    from app.models.account import RegistrationProof

    member, owner, body = setup(client)
    _, payload = issue(client, owner, body)
    with client.app.state.session_factory.begin() as db:
        db.query(RegistrationProof).filter_by(user_id=body["user_id"]).delete()
    assert client.post(RESET, json=payload).status_code == 400
    assert client.get("/api/v1/auth/me", headers=member).is_success
