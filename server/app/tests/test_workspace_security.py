"""后台各入口单独验证，绝不通过普通登录夹具隐式取得权限。"""

import base64
import secrets
import time
from datetime import timedelta

import bcrypt
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from app.models import Message
from app.models.account import RecoveryRequest
from app.tests.test_owner_recovery import REQUESTS, RESET, issue, setup

ROOT = "/api/v1"
WORK = ROOT + "/owner/workspace-session"
ADMIN = {"email": "admin@test.com", "password": "Admin2028"}


def raw(client):
    token = client.post(ROOT + "/auth/login", json=ADMIN).json()["data"]["access_token"]
    return {"Authorization": "Bearer " + token}


def test_workspace_requires_independent_mfa(client):
    user = raw(client)
    for path in (
        "/admin/overview",
        "/admin/export",
        "/admin/members",
        "/admin/config",
        "/admin/ai/models",
        "/admin/commerce/orders",
    ):
        assert client.get(ROOT + path, headers=user).status_code == 403, path
    assert (
        client.put(
            ROOT + "/admin/config", headers=user, json={"registration_open": False}
        ).status_code
        == 403
    )
    settings = client.app.state.settings
    seed = secrets.token_bytes(20)
    settings.workspace_subject = "staff"
    settings.workspace_password_hash = bcrypt.hashpw(
        b"fixture-only", bcrypt.gensalt(rounds=4)
    ).decode()
    settings.workspace_totp_secret = base64.b32encode(seed).decode()
    proof = {"subject": "staff", "password": "fixture-only"}
    assert client.post(WORK, headers=user, json=proof).status_code == 400
    for _ in range(2):
        proof["otp"] = TOTP(seed, 6, SHA1(), 30).generate(int(time.time())).decode()
        result = client.post(WORK, headers=user, json=proof)
        if result.is_success:
            break
    assert result.is_success and "httponly" in result.headers["set-cookie"].lower()
    assert client.post(WORK, headers=user, json=proof).status_code == 403
    assert client.get(ROOT + "/admin/overview", headers=user).is_success
    assert client.get(ROOT + "/admin/export", headers=user).is_success
    assert client.get(ROOT + "/admin/members").status_code == 401
    assert client.get(ROOT + "/admin/members", headers=raw(client)).status_code == 403
    assert client.get(REQUESTS + "/latest/1", headers=user).status_code == 403
    assert client.delete(WORK, headers=user).is_success
    assert client.get(ROOT + "/admin/members", headers=user).status_code == 403


def test_recovery_status_after_interruption(client, monkeypatch):
    member, owner, body = setup(client)
    path, payload = issue(client, owner, body)
    latest = REQUESTS + "/latest/" + str(body["user_id"])
    assert client.get(latest, headers=owner).json()["data"]["id"] == path.split("/")[-1]
    assert client.get(latest, headers=member).status_code == 403
    with client.app.state.session_factory.begin() as db:
        ticket = db.query(RecoveryRequest).one()
        ticket.status = "queued"
        ticket.created_at -= timedelta(minutes=3)
    assert client.get(latest, headers=owner).json()["data"]["status"] == "failed"
    assert client.post(RESET, json=payload).status_code == 400
    assert client.post(REQUESTS, json=body, headers=owner).json()["data"]["status"] == "failed"
    second = client.post(
        REQUESTS, json=body | {"key": secrets.token_hex(16)}, headers=owner
    ).json()["data"]
    assert second["status"] == "sent"
    assert client.post(RESET, json=payload).status_code == 400
    for _ in range(2):
        assert client.post(REQUESTS + "/" + second["id"] + "/revoke", headers=owner).is_success
    with client.app.state.session_factory() as db:
        assert db.query(Message).filter_by(kind="security", user_id=body["user_id"]).count() == 4


def test_completion_notice_once(client):
    _, owner, body = setup(client)
    _, payload = issue(client, owner, body)
    for status in [200, 400]:
        assert client.post(RESET, json=payload).status_code == status
    with client.app.state.session_factory() as db:
        notices = db.query(Message).filter_by(kind="security", user_id=body["user_id"]).all()
        assert len(notices) == 2 and all(payload["code"] not in m.content for m in notices)


def test_all_declared_admin_endpoints_require_workspace(client):
    """遍历公开路由的每个 HTTP 方法，普通管理员令牌必须先经过后台身份验证。"""
    import re

    headers = raw(client)
    checked = set()
    errors = []
    for path, operations in client.app.openapi()["paths"].items():
        if not path.startswith(ROOT + "/admin/"):
            continue
        for method in operations.keys() & {"put", "post", "delete", "patch", "get"}:
            url = re.sub(r"\{[^}]+\}", "1", path)
            result = client.request(method, url, headers=headers)
            checked.add((path, method))
            if result.status_code != 403 or result.json().get("code") != 40318:
                errors.append((path, method, result.status_code, result.json().get("code")))
    assert len(checked) >= 50
    print("后台方法数", len(checked))
    assert not errors, errors
