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


def test_replacement_notifies_revocation_once(client):
    _, owner, body = setup(client)
    path, old = issue(client, owner, body)
    with client.app.state.session_factory.begin() as db:
        db.query(RecoveryRequest).one().created_at -= timedelta(minutes=3)
    second = body | {"key": secrets.token_hex(16)}
    for _ in range(2):
        assert client.post(REQUESTS, json=second, headers=owner).is_success
    assert client.get(path, headers=owner).json()["data"]["status"] == "revoked"
    assert client.post(RESET, json=old).status_code == 400
    with client.app.state.session_factory() as db:
        assert (
            db.query(Message).filter_by(user_id=body["user_id"], title="恢复工单已撤销").count()
            == 1
        )


def test_named_operators_and_rotation(client):
    from app.config import WorkspaceOperator
    from app.models import Audit, User

    user = raw(client)
    with client.app.state.session_factory.begin() as db:
        db.add(
            User(
                email="second@example.invalid",
                password_hash=db.get(User, 1).password_hash,
                role="admin",
                nickname="审阅",
            )
        )
    settings = client.app.state.settings

    def profile(uid, name, access):
        return WorkspaceOperator.model_validate(
            {
                "admin_id": uid,
                "subject": name,
                "access": access,
                "password_hash": bcrypt.hashpw(b"fixture", bcrypt.gensalt(rounds=4)).decode(),
                "totp_secret": base64.b32encode(secrets.token_bytes(20)).decode(),
            }
        )

    def proof(row):
        seed = base64.b32decode(row.totp_secret)
        return {
            "subject": row.subject,
            "password": "fixture",
            "otp": TOTP(seed, 6, SHA1(), 30).generate(int(time.time())).decode(),
        }

    staff = profile(1, "finance", "full")
    reader = profile(2, "observer", "overview")
    settings.workspace_operators = [staff, reader]
    assert client.post(WORK, headers=user, json=proof(reader)).status_code == 403
    assert client.post(WORK, headers=user, json=proof(staff)).is_success
    assert client.get(ROOT + "/admin/export", headers=user).is_success
    settings.workspace_operators = [profile(1, "finance", "full"), reader]
    assert client.get(ROOT + "/admin/export", headers=user).status_code == 403
    data = client.post(
        ROOT + "/auth/login", json={**ADMIN, "email": "second@example.invalid"}
    ).json()["data"]
    second = {"Authorization": "Bearer " + data["access_token"]}
    assert client.post(WORK, headers=second, json=proof(reader)).is_success
    assert client.get(ROOT + "/admin/overview", headers=second).is_success
    assert client.get(ROOT + "/admin/export", headers=second).status_code == 403
    assert (
        client.put(
            ROOT + "/admin/config", headers=second, json={"registration_open": False}
        ).status_code
        == 403
    )
    settings.workspace_operators = []
    assert client.get(WORK, headers=second).status_code == 403
    with client.app.state.session_factory() as db:
        assert {r.detail for r in db.query(Audit).filter_by(action="workspace.mfa")} == {
            "finance",
            "observer",
        }


def test_privileged_rotation_across_app_instances(client):
    """不同连接池共用一套隔离库，更新后旧服务不能继续签发或验证。"""
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.tests.conftest import workspace_fixture, workspace_proof

    _, owner, body = setup(client)
    lookup = REQUESTS + "/latest/" + str(body["user_id"])
    settings = client.app.state.settings
    user = raw(client)
    seed = workspace_fixture(settings)
    assert client.post(WORK, headers=user, json=workspace_proof(seed)).is_success
    assert client.get(WORK, headers=user).is_success
    assert client.get(lookup, headers=owner).is_success
    fresh = settings.model_copy(update={"privileged_policy_revision": 2})
    new_seed = workspace_fixture(fresh)
    with TestClient(create_app(fresh)) as current:
        assert client.get(WORK, headers=user).status_code == 403
        assert client.get(lookup, headers=owner).status_code == 403
        assert (
            client.post(
                WORK, headers=user, json=workspace_proof(workspace_fixture(settings))
            ).status_code
            == 403
        )
        assert current.post(WORK, headers=user, json=workspace_proof(new_seed)).is_success
        assert current.get(ROOT + "/admin/overview", headers=user).is_success
        assert current.get(lookup, headers=owner).status_code == 403
        # 同版本异配置与旧版本滚回均不得覆盖当前授权。
        for version in (2, 1, 0):
            other = settings.model_copy(update={"privileged_policy_revision": version})
            other_seed = workspace_fixture(other)
            with TestClient(create_app(other)) as older:
                assert (
                    older.post(WORK, headers=user, json=workspace_proof(other_seed)).status_code
                    == 403
                )
            assert current.get(WORK, headers=user).is_success
        with TestClient(
            create_app(
                fresh.model_copy(
                    update={"privileged_policy_revision": 3, "workspace_operators": []}
                )
            )
        ) as revoked:
            assert revoked.get(ROOT + "/auth/me", headers=user).is_success
            assert current.get(WORK, headers=user).status_code == 403


def test_private_restore_keeps_newer_policy(client, tmp_path):
    import sqlite3
    from contextlib import closing

    from app.infra.services.backup import create_backup, verify_and_restore
    from app.modules.account.services.privileged_policy import activate

    settings = client.app.state.settings
    settings.privileged_policy_revision = 1
    activate(client.app.state)
    old = create_backup(settings, tmp_path)
    settings.privileged_policy_revision = 2
    settings.workspace_operators = []
    activate(client.app.state)
    reference = create_backup(settings, tmp_path)
    target = tmp_path / "fresh"
    verify_and_restore(old, target, privacy_reference=reference)
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert db.execute("SELECT revision FROM privileged_policy").fetchone() == (2,)


def test_rotation_in_another_process_blocks_inflight_config(client, monkeypatch):
    """配置请求已过入口验证。另一个解释器的撤销提交后，旧请求不得落库。"""
    import subprocess
    import sys

    from app.models import Config
    from app.modules.account.services import workspace
    from app.tests.conftest import workspace_fixture, workspace_proof

    state = client.app.state
    headers = raw(client)
    seed = workspace_fixture(state.settings)
    assert client.post(WORK, headers=headers, json=workspace_proof(seed)).is_success
    original = workspace.verify
    rotated = []

    def verified(*args):
        result = original(*args)
        if not rotated:
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    """
import sys
from types import SimpleNamespace
from app.config import Settings
from app.database import make_database
from app.modules.account.services.privileged_policy import activate
settings = Settings(environment="test", database_url=sys.stdin.read(),
                    privileged_policy_revision=1, workspace_operators=[])
engine, factory = make_database(settings.database_url)
activate(SimpleNamespace(settings=settings, secret="isolated", session_factory=factory))
engine.dispose()
""",
                ],
                input=state.settings.database_url,
                text=True,
                timeout=30,
                check=True,
            )
            rotated.append(True)
        return result

    monkeypatch.setattr(workspace, "verify", verified)
    path = ROOT + "/admin/config"
    response = client.put(path, headers=headers, json={"site_name": "撤销后不可写"})
    assert rotated and response.status_code == 403
    assert client.get(WORK, headers=headers).status_code == 403
    with state.session_factory() as db:
        row = db.get(Config, "site_name")
        assert not row or "撤销后不可写" not in row.config_value
        assert not db.get(Config, "admin_config_revision")
