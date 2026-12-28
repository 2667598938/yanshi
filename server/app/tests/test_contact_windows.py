"""运营联系方式的 UTC 展示窗口、旧表单兼容和并发编辑。"""

from datetime import datetime

import pytest

from app.models import Audit
from app.modules.operations.services import operations
from app.tests.test_group_v1 import headers
from app.tests.test_operations import h, member
from app.tests.test_refund_integrity import race

ROOT = "/api/v1/admin/operation/contacts"
VISIBLE = "/api/v1/operation/contacts"
BASE = {"name": "客服窗口", "channel": "email", "account": "test@example.invalid"}


def create(client, admin, **fields):
    result = client.post(ROOT, headers=admin, json={**BASE, **fields})
    assert result.status_code == 200, result.text
    return result.json()["data"]


@pytest.mark.parametrize("end", ["2026-12-26T05:00:00", "2026-12-26T00:00:00-05:00"])
def test_contact_inclusive_utc_window(client, monkeypatch, end):
    admin = headers(client)
    user = h(member(client, admin)["access_token"])
    row = create(client, admin, starts_at="2026-12-26T11:00:00+08:00", ends_at=end)
    assert row["starts_at"] == "2026-12-26T03:00:00Z"
    assert row["ends_at"] == "2026-12-26T05:00:00Z"
    path = f"{ROOT}/{row['id']}"
    assert client.patch(path, headers=user, json={"active": False}).status_code == 403
    for hour in [2, 3, 4, 5, 6]:
        monkeypatch.setattr(operations, "utcnow", lambda hour=hour: datetime(2026, 12, 26, hour))
        visible = client.get(VISIBLE, headers=user).json()["data"]
        assert visible == ([row] if 3 <= hour <= 5 else [])
    result = client.patch(path, headers=admin, json={"ends_at": "2026-12-26T15:30:00+08:00"})
    assert result.json()["data"]["ends_at"] == "2026-12-26T07:30:00Z"
    clear = client.patch(path, headers=admin, json={"starts_at": None, "ends_at": None})
    assert clear.json()["data"]["starts_at"] is clear.json()["data"]["ends_at"] is None


def test_contact_patch_validates_merged_window_without_side_effects(client):
    admin = headers(client)
    row = create(client, admin, starts_at="2026-12-26T03:00:00Z", ends_at="2026-12-26T05:00:00Z")
    path = f"{ROOT}/{row['id']}"
    for payload in [
        {"ends_at": "2026-12-26T02:00:00Z"},
        {"starts_at": row["ends_at"]},
        {"starts_at": "0001-01-01T00:00:00+08:00"},
        {"id": row["id"] + 1},
        {"owner_id": 2},
        {**row, "name": "回传", "starts_at": "2026-12-25T19:00:00Z"},
        *({key: None} for key in row if key not in ("starts_at", "ends_at")),
    ]:
        response = client.patch(path, headers=admin, json=payload)
        assert response.status_code == 400, payload
    bad = {**BASE, "starts_at": "2026-12-26T08:00:00Z", "ends_at": "2026-12-26T13:00:00+08:00"}
    assert client.post(ROOT, headers=admin, json=bad).status_code == 400
    assert client.get(ROOT, headers=admin).json()["data"] == [row]
    with client.app.state.session_factory() as db:
        assert db.query(Audit).filter_by(action="admin.operation.contact.update").count() == 0


def test_contact_echo_cannot_overwrite_newer_version_or_reenable(client):
    admin = headers(client)
    row = create(client, admin)
    path = f"{ROOT}/{row['id']}"

    def patch(**fields):
        return client.patch(path, headers=admin, json=fields)

    assert patch(**row).json()["data"] == row
    assert patch(updated_at="2026-01-01T00:00:00Z", active=False).status_code == 409
    results = race(lambda: patch(**{**row, "name": "新客服"}))
    assert sorted(r.status_code for r in results) == [200, 409]
    updated = next(r.json()["data"] for r in results if r.status_code == 200)
    assert updated["version"] == row["version"] + 1 and updated["name"] == "新客服"
    assert client.delete(path, headers=admin).status_code == 200
    assert patch(**updated).status_code == 409
    assert client.get(VISIBLE, headers=admin).json()["data"] == []


def test_contact_qr_requires_live_ops_attachment(client):
    from app.tests.test_attachment import upload

    admin = headers(client)
    viewer = h(member(client, admin)["access_token"])
    base = "/api/v1/attachments"
    assert upload(client, base + "/image", viewer, "ops").status_code == 403
    private = upload(client, base + "/image", viewer, "proof").json()["data"]["key"]
    key = upload(client, base + "/image", admin, "ops").json()["data"]["key"]
    row = create(client, admin, channel="wechat_qr", qr_key=key)
    path = f"{ROOT}/{row['id']}"
    view = client.get(base + "/view", params={"key": key}, headers=viewer)
    assert view.status_code == 200 and view.headers["content-type"] == "image/jpeg"
    for invalid in (private, "ops/1/missing.jpg"):
        assert client.post(ROOT, json={**BASE, "qr_key": invalid}, headers=admin).status_code == 400
        assert client.patch(path, json={"qr_key": invalid}, headers=admin).status_code == 400
        assert client.get(VISIBLE, headers=viewer).json()["data"] == [row]
    assert client.delete(base, headers=admin, params={"key": key}).status_code == 200
    assert client.get(VISIBLE, headers=viewer).json()["data"] == [{**row, "qr_key": ""}]
    assert client.patch(path, json={"qr_key": key}, headers=admin).status_code == 400
    assert client.patch(path, json={"qr_key": ""}, headers=admin).is_success
