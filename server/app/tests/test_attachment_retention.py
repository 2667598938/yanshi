"""Prove stored objects survive personal cleanup after business submission."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

import pytest
from sqlalchemy import select

from app.models import Attachment
from app.services import attachments, coupon
from app.services.image_storage import ImageStorage
from app.tests.conftest import login
from app.tests.test_attachment import upload
from app.tests.test_help_versions import upload_ops
from app.tests.test_operations import h, member, setup_contact
from app.time import utcnow

ROOT = "/api/v1/attachments"


def age(client, *keys):
    with client.app.state.session_factory() as db:
        rows = db.scalars(select(Attachment).where(Attachment.object_key.in_(keys))).all()
        assert len(rows) == len(keys)
        for row in rows:
            row.created_at = utcnow() - timedelta(hours=25)
        db.commit()


def view(client, headers, key):
    return client.get(ROOT + "/view", headers=headers, params={"key": key})


def manual_order(client):
    token = login(client, "admin@test.com", "Admin2028")["access_token"]
    admin = h(token)
    buyer = h(member(client, admin)["access_token"])
    setup_contact(client, admin)
    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=buyer,
        json={"sku": "vip_monthly", "idempotency_key": "keep-order-images"},
    ).json()["data"]["order_no"]
    url = "/api/v1/commerce/manual-orders/" + order
    return token, admin, buyer, url


@pytest.mark.parametrize("action", ["delete", "reclaim"])
def test_business_references_survive_cleanup(client, action):
    token, admin, buyer, url = manual_order(client)
    proof, ticket, unused = [
        upload(client, ROOT + "/image", buyer, biz="proof").json()["data"]["key"] for _ in range(3)
    ]
    assert (
        client.post(url + "/proof", headers=buyer, json={"proof_keys": [proof]}).json()["data"][
            "status"
        ]
        == "awaiting_review"
    )
    assert (
        client.post(
            "/api/v1/support/tickets",
            headers=buyer,
            json={
                "category": "learning",
                "subject": "附件保留",
                "description": "请确认这一份附件可以正常查看",
                "attachment_keys": [ticket],
            },
        ).status_code
        == 200
    )
    category = client.post(
        "/api/v1/admin/help/categories", headers=admin, json={"name": "指南", "slug": "guide"}
    ).json()["data"]["id"]
    picture = upload_ops(client, token)
    article = client.post(
        "/api/v1/admin/help/articles",
        headers=admin,
        json={
            "category_id": category,
            "title": "如何使用帮助",
            "slug": "help-user",
            "summary": "支付说明",
            "content": "登录后选择对应的帮助项",
            "content_format": "markdown",
            "image_keys": [picture],
        },
    ).json()["data"]["id"]
    path = f"/api/v1/admin/help/articles/{article}"
    assert client.post(path + "/publish", headers=admin).is_success
    protected = [(buyer, proof), (buyer, ticket), (admin, picture)]
    before = {}
    for headers, key in protected:
        image = view(client, headers, key)
        assert image.is_success
        before[key] = image.content
    if action == "delete":
        for headers, key in [*protected, (admin, proof)]:
            assert client.delete(ROOT, headers=headers, params={"key": key}).status_code == 409
        assert client.delete(ROOT, headers=buyer, params={"key": unused}).is_success
    else:
        age(client, proof, ticket, unused, picture)
        for headers, count in [(buyer, 1), (admin, 0)]:
            assert (
                client.get(ROOT + "/storage", headers=headers).json()["data"]["orphan_count"]
                == count
            )
            assert (
                client.post(ROOT + "/reclaim", headers=headers).json()["data"]["deleted"] == count
            )
    assert view(client, buyer, unused).status_code == 404
    for headers, key in protected:
        assert view(client, headers, key).content == before[key]
    assert client.get(url, headers=buyer).json()["data"]["proof_urls"]
    assert client.get("/api/v1/help/articles/help-user", headers=buyer).json()["data"][
        "image_keys"
    ] == [picture]
    # The old revision must remain usable even after removing the current reference.
    assert client.patch(path, headers=admin, json={"image_keys": []}).is_success
    assert client.delete(ROOT, headers=admin, params={"key": picture}).status_code == 409
    assert view(client, admin, picture).content == before[picture]


def test_proof_reference_committing_while_delete_waits(client, monkeypatch):
    _, _, buyer, url = manual_order(client)
    proof = upload(client, ROOT + "/image", buyer, biz="proof").json()["data"]["key"]
    retained, deleting, finish = Event(), Event(), Event()
    retain, lock = coupon.retain, attachments.lock_attachments

    def wait_for_delete(db, order):
        retained.set()
        assert finish.wait(10)
        return retain(db, order)

    def notify_lock(db, **kwargs):
        if retained.is_set():
            deleting.set()
        return lock(db, **kwargs)

    monkeypatch.setattr(coupon, "retain", wait_for_delete)
    monkeypatch.setattr(attachments, "lock_attachments", notify_lock)
    with ThreadPoolExecutor(max_workers=2) as pool:
        submit = pool.submit(
            client.post, url + "/proof", headers=buyer, json={"proof_keys": [proof]}
        )
        try:
            assert retained.wait(10)
            delete = pool.submit(client.delete, ROOT, headers=buyer, params={"key": proof})
            assert deleting.wait(10)
        finally:
            finish.set()
        assert submit.result().status_code == 200
        assert delete.result().status_code == 409
    assert view(client, buyer, proof).is_success


def test_reclaim_storage_failure_preserves_unsubmitted_proof_for_retry(client, monkeypatch):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    unused = upload(client, ROOT + "/image", admin, biz="proof").json()["data"]["key"]
    age(client, unused)

    def fail(storage, key):
        raise OSError("local object temporarily unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(ImageStorage, "delete", fail)
        outcome = client.post(ROOT + "/reclaim", headers=admin).json()["data"]
        assert (outcome["failed"], outcome["deleted"], outcome["freed_bytes"]) == (1, 0, 0)
    assert view(client, admin, unused).is_success
    assert client.post(ROOT + "/reclaim", headers=admin).json()["data"]["deleted"] == 1
