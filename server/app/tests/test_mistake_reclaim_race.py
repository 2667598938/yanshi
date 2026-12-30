"""Two sessions of one synthetic user competing for an aged, unbound upload."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from sqlalchemy import select

from app.models import Audit
from app.services import attachments, sync
from app.tests.test_attachment import retry_upload
from app.tests.test_attachment_retention import ROOT, age, view
from app.tests.test_sync import headers, op_id, send


def bind(client, auth, field, key):
    record = {"type": "mistake", "id": "mk-1", field: [key]}
    return send(client, auth, op_id(), [{"id": "mk-1", "expectedRevision": 0, "record": record}])


@pytest.mark.parametrize("field", ["images", "answerImages"])
def test_device_b_reclaim_then_device_a_rebinds_original(client, field):
    a, b = headers(client), headers(client)
    slot = f"{field}:0:mk-1"
    initial = retry_upload(client, a, slot).json()["data"]
    old = initial["key"]
    age(client, old)
    storage = ROOT + "/storage?include_candidates=true"
    assert client.get(storage, headers=b).json()["data"]["candidates"][0]["key"] == old
    freed = client.post(ROOT + "/reclaim-selected", headers=b, json=[old]).json()["data"]
    assert freed["deleted"] == 1 and freed["freed_bytes"] == initial["size"]
    assert view(client, a, old).status_code == 404
    rejected = bind(client, a, field, old)
    assert rejected.status_code == 400
    assert rejected.json()["data"]["reason"] == "invalid_mistake_images"
    assert client.get(storage, headers=b).json()["data"]["used_bytes"] == 0
    new = retry_upload(client, a, slot).json()["data"]
    assert new["key"] != old
    assert retry_upload(client, a, slot).json()["data"] == new
    assert bind(client, a, field, new["key"]).is_success
    age(client, new["key"])
    summary = client.get(storage, headers=b).json()["data"]
    assert summary["used_bytes"] == new["size"] and not summary["candidates"]
    assert view(client, a, new["key"]).is_success
    with client.app.state.session_factory() as db:
        assert db.scalars(select(Audit.detail).where(Audit.action == "image.reclaim")).all() == [
            "marked 1 items"
        ]


def test_reclaim_rechecks_reference_after_waiting_for_sync(client, monkeypatch):
    a, b = headers(client), headers(client)
    key = retry_upload(client, a).json()["data"]["key"]
    age(client, key)
    locked, entering, release = Event(), Event(), Event()
    check, orphans = sync._check_mistake_images, attachments.orphan_attachments

    def pause_after_lock(*args, **kwargs):
        check(*args, **kwargs)
        locked.set()
        assert release.wait(15)

    def entering_reclaim(*args, **kwargs):
        entering.set()
        return orphans(*args, **kwargs)

    monkeypatch.setattr(sync, "_check_mistake_images", pause_after_lock)
    monkeypatch.setattr(attachments, "orphan_attachments", entering_reclaim)
    with ThreadPoolExecutor(max_workers=2) as pool:
        submit = pool.submit(bind, client, a, "images", key)
        try:
            assert locked.wait(15)
            reclaim = pool.submit(client.post, ROOT + "/reclaim-selected", headers=b, json=[key])
            assert entering.wait(15)
        finally:
            release.set()
        assert submit.result().is_success
        assert reclaim.result().json()["data"]["deleted"] == 0
    assert view(client, a, key).is_success
