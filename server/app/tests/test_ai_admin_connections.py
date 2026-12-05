"""Integration checks for the Owner platform connection API."""

import base64
import json

from sqlalchemy import select

from app.models import AIPlatformConnection, Audit, User
from app.services import ai_key, ai_owner
from app.tests.conftest import login
from app.tests.test_ai import ADMIN, h

PREFIX = "/api/v1/admin/ai/connections"
FAKE_KEY = "synthetic-platform-first-key"
NEW_FAKE_KEY = "synthetic-platform-rotated-key"
TOTP_SEED = base64.b32encode(b"synthetic test seed only").decode()
PAYLOAD = {"provider_id": "deepseek", "display_name": "平台连接", "api_key": FAKE_KEY}


def test_non_owner_admin_cannot_access_platform_keys(client):
    owner = h(login(client, **ADMIN)["access_token"])
    response = client.post(
        "/api/v1/admin/members", headers=owner,
        json={"email": "second-admin@test.com", "nickname": "普通管理员", "password": "Admin2029"},
    )
    assert response.status_code == 200, response.text
    with client.app.state.session_factory() as db:
        admin = db.scalar(select(User).where(User.email == "second-admin@test.com"))
        admin.role = "admin"
        db.commit()
    second_admin = h(login(client, "second-admin@test.com", "Admin2029")["access_token"])
    assert client.get(PREFIX, headers=second_admin).status_code == 403
    assert client.post(PREFIX, headers=second_admin, json=PAYLOAD).status_code == 403
    assert client.get(PREFIX, headers=owner).json()["data"] == []


def test_owner_platform_credential_create_rotate_and_disable(client, monkeypatch):
    header = h(login(client, **ADMIN)["access_token"])
    settings = client.app.state.settings
    settings.ai_platform_key_enc_secret = "synthetic-platform-master-key-only-for-tests"
    settings.ai_platform_key_enc_version = "platform-1"
    settings.ai_owner_totp_secret = ""
    assert client.post(PREFIX, headers=header, json=PAYLOAD).status_code == 403
    settings.ai_owner_totp_secret = TOTP_SEED

    def with_proof(step):
        monkeypatch.setattr(ai_owner, "time", lambda: step * 30)
        proof = ai_owner._totp_code(base64.b32decode(TOTP_SEED), step)
        return {**header, "X-AI-Owner-TOTP": proof}

    create_header = with_proof(100)
    created = client.post(PREFIX, headers=create_header, json=PAYLOAD)
    assert created.status_code == 201, created.text
    assert FAKE_KEY not in created.text
    item = created.json()["data"]
    url = f"{PREFIX}/{item['connection_id']}"
    assert item["credential_version"] == item["revision"] == 1
    assert item["enabled"] is False
    assert item["key_mask"] == ai_key.mask(FAKE_KEY)
    assert len(item["key_fingerprint"]) == 24
    assert "key_cipher" not in item
    assert client.post(PREFIX, headers=create_header, json=PAYLOAD).status_code == 403

    rotated = client.post(
        f"{url}/rotate", headers=with_proof(101),
        json={"expected_revision": 1, "api_key": NEW_FAKE_KEY},
    )
    assert rotated.status_code == 200, rotated.text
    latest = rotated.json()["data"]
    assert latest["credential_version"] == latest["revision"] == 2
    assert latest["key_fingerprint"] != item["key_fingerprint"]
    assert NEW_FAKE_KEY not in rotated.text

    stale = client.patch(url, headers=with_proof(102), json={"enabled": True, "expected_revision": 1})
    assert stale.status_code == 409, stale.text
    enabled = client.patch(url, headers=with_proof(103), json={"enabled": True, "expected_revision": 2})
    assert enabled.json()["data"]["enabled"] is True
    disabled = client.patch(url, headers=with_proof(104), json={"enabled": False, "expected_revision": 3})
    assert disabled.json()["data"]["enabled"] is False
    listed = client.get(PREFIX, headers=header).json()["data"]
    assert listed == [disabled.json()["data"]]
    assert client.get(url, headers=header).json()["data"] == listed[0]

    with client.app.state.session_factory() as db:
        row = db.get(AIPlatformConnection, item["connection_id"])
        assert row.key_cipher.startswith("v2.platform-1.")
        assert ai_key.decrypt_credential(
            settings, client.app.state.secret, row.key_cipher,
            scope="platform", connection_id=row.connection_id, generation=2,
        ) == NEW_FAKE_KEY
        details = db.scalars(select(Audit.detail).where(Audit.action.like("ai.platform.%"))).all()
        assert len(details) == 4
        assert row.connection_id in json.dumps(details)
        assert FAKE_KEY not in json.dumps(details)
        assert NEW_FAKE_KEY not in json.dumps(details)
