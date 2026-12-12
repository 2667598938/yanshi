"""合成对象：人工订单/客服凭证的读取权限与传输契约。"""

from sqlalchemy import select

from app.models import Attachment
from app.services.image_storage import ImageStorage
from app.tests.conftest import login
from app.tests.test_attachment import ADMIN, upload
from app.tests.test_operations import h, member
from app.time import utcnow


def test_proof_keeps_access_check_no_store_and_no_redirect(client, monkeypatch):
    admin = h(login(client, **ADMIN)["access_token"])
    owner = h(member(client, admin, "proof-first@test.invalid")["access_token"])
    other = h(member(client, admin, "proof-second@test.invalid")["access_token"])
    key = upload(client, "/api/v1/attachments/image", owner, biz="proof").json()["data"]["key"]
    view = "/api/v1/attachments/view"
    params = {"key": key}
    with client.app.state.session_factory() as db:
        row = db.scalar(select(Attachment).where(Attachment.object_key == key))
        row.storage_backend = "qiniu"
        db.commit()

    calls = []
    monkeypatch.setattr(
        ImageStorage,
        "read_private",
        lambda self, k: calls.append((self.s.image_storage, k)) or b"fake-private",
    )
    monkeypatch.setattr(ImageStorage, "presigned_url", lambda *args: "/not-used")
    assert client.get(view, params=params).status_code == 401
    assert client.get(view, headers=other, params=params).status_code == 404
    assert not calls
    for headers in (owner, admin):
        response = client.get(view, headers=headers, params=params, follow_redirects=False)
        assert response.status_code == 200 and response.content == b"fake-private"
        assert response.headers["cache-control"] == "private, no-store"
        assert "location" not in response.headers
    with client.app.state.session_factory() as db:
        row = db.scalar(select(Attachment).where(Attachment.object_key == key))
        row.deleted_at = utcnow()
        db.commit()
    for headers in (owner, admin):
        assert client.get(view, headers=headers, params=params).status_code == 404
    assert calls == [("qiniu", key)] * 2
