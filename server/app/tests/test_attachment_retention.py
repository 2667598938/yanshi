"""Prove stored objects survive personal cleanup after business submission."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

import pytest
from sqlalchemy import select
from starlette.staticfiles import StaticFiles

from app.models import Attachment, MarketingCampaign
from app.services import attachments, coupon
from app.services import help as help_service
from app.services.image_storage import ImageStorage
from app.tests.conftest import login
from app.tests.test_attachment import upload
from app.tests.test_attachment_recovery import FakeBucket
from app.tests.test_help_versions import upload_ops
from app.tests.test_marketing import create_campaign, publish
from app.tests.test_operations import h, member, setup_contact
from app.time import utcnow

ROOT = "/api/v1/attachments"
CAMPAIGNS = "/api/v1/admin/marketing/campaigns"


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


@pytest.fixture(params=["local", "qiniu"])
def retention_store(client, request, tmp_path, monkeypatch):
    settings = client.app.state.settings
    if request.param == "local":
        return settings.image_directory

    # Keep simulated cloud bytes separate from local storage. TestClient follows
    # the application's redirect inside this disposable ASGI app only.
    root = tmp_path / "synthetic-bucket"
    root.mkdir()
    client.app.mount("/synthetic-bucket", StaticFiles(directory=root))

    class RedirectBucket(FakeBucket):
        def generate_presigned_url(self, operation, *, Params, ExpiresIn):
            assert operation == "get_object" and Params["Bucket"] == "synthetic"
            assert ExpiresIn > 0
            return "/synthetic-bucket/" + Params["Key"]

    monkeypatch.setattr(settings, "image_storage", "qiniu")
    monkeypatch.setattr(settings, "qiniu_access_key", "fixture")
    monkeypatch.setattr(settings, "qiniu_bucket", "synthetic")
    monkeypatch.setattr(ImageStorage, "_s3_client", lambda self: RedirectBucket(root))
    return root


@pytest.mark.parametrize("action", ["delete", "reclaim"])
def test_business_references_survive_cleanup(client, action, retention_store):
    check_business_references(client, action, retention_store, view)


def check_business_references(client, action, retention_store, read):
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
        image = read(client, headers, key)
        assert image.is_success
        before[key] = image.content
        assert before[key] and (retention_store / key).read_bytes() == before[key]
    assert (retention_store / unused).is_file()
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
    assert read(client, buyer, unused).status_code == 404
    assert not (retention_store / unused).exists()
    for headers, key in protected:
        assert read(client, headers, key).content == before[key]
        assert (retention_store / key).read_bytes() == before[key]
    assert client.get(url, headers=buyer).json()["data"]["proof_urls"]
    assert client.get("/api/v1/help/articles/help-user", headers=buyer).json()["data"][
        "image_keys"
    ] == [picture]
    # The old revision must remain usable even after removing the current reference.
    assert client.patch(path, headers=admin, json={"image_keys": []}).is_success
    assert client.delete(ROOT, headers=admin, params={"key": picture}).status_code == 409
    assert read(client, admin, picture).content == before[picture]


def test_help_revision_commits_while_upload_waits_for_image(client, monkeypatch):
    if client.app.state.engine.dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL row and foreign key locks")
    token = login(client, "admin@test.com", "Admin2028")["access_token"]
    admin = h(token)
    key = upload_ops(client, token)
    category = client.post(
        "/api/v1/admin/help/categories", headers=admin, json={"name": "文档", "slug": "media"}
    ).json()["data"]
    path = "/api/v1/admin/help/articles"
    article = client.post(
        path,
        headers=admin,
        json={
            "category_id": category["id"],
            "title": "配图测试",
            "slug": "images",
            "content": "初稿",
        },
    ).json()["data"]
    path += f"/{article['id']}"
    locked, checking = Event(), Event()
    snapshot, used = help_service._snapshot, attachments.used_bytes

    def after_validation(db, row, actor_id):
        locked.set()
        assert checking.wait(10)
        return snapshot(db, row, actor_id)

    def quota(db, user_id, *, lock=False):
        if lock:
            checking.set()
        return used(db, user_id, lock=lock)

    monkeypatch.setattr(help_service, "_snapshot", after_validation)
    monkeypatch.setattr(attachments, "used_bytes", quota)
    with ThreadPoolExecutor(max_workers=2) as pool:
        edit = pool.submit(client.patch, path, headers=admin, json={"image_keys": [key]})
        assert locked.wait(10)
        other = pool.submit(upload_ops, client, token)
        assert edit.result(timeout=20).status_code == 200
        assert other.result(timeout=20) != key
    revisions = client.get(path + "/revisions", headers=admin).json()["data"]
    assert any(row["image_keys"] == [key] for row in revisions)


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


def test_reclaim_storage_failure_retains_charged_tombstone_for_retry(
    client, monkeypatch, retention_store
):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    unused = upload(client, ROOT + "/image", admin, biz="proof").json()["data"]["key"]
    age(client, unused)
    state = client.app.state
    cloud = state.settings.image_storage == "qiniu"
    path = retention_store / unused
    size = path.stat().st_size
    if cloud:
        # A later switch of the default backend must not redirect the retry.
        local = state.settings.image_directory / unused
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(b"unrelated local file")
        monkeypatch.setattr(state.settings, "image_storage", "local")

    def unavailable(storage, key):
        raise OSError("local object temporarily unavailable")

    delete_object = FakeBucket.delete_object

    def lost_ack(bucket, **kwargs):
        delete_object(bucket, **kwargs)
        raise TimeoutError("object removed but no acknowledgement")

    with monkeypatch.context() as patch:
        if cloud:
            patch.setattr(FakeBucket, "delete_object", lost_ack)
        else:
            patch.setattr(ImageStorage, "delete", unavailable)
        outcome = client.post(ROOT + "/reclaim", headers=admin).json()["data"]
        assert (outcome["failed"], outcome["deleted"], outcome["freed_bytes"]) == (1, 0, 0)
    # A timeout may have removed the bytes. Never reactivate an uncertain key.
    assert path.exists() == (not cloud)
    assert view(client, admin, unused).status_code == 404
    summary = client.get(ROOT + "/storage", headers=admin).json()["data"]
    assert summary["used_bytes"] == size and summary["orphan_count"] == 0
    assert attachments.purge_deleted_attachments(state.session_factory, state.settings) == 1
    assert attachments.purge_deleted_attachments(state.session_factory, state.settings) == 0
    assert not path.exists()
    if cloud:
        assert local.read_bytes() == b"unrelated local file"
    assert client.get(ROOT + "/storage", headers=admin).json()["data"]["used_bytes"] == 0


def test_school_ticket_and_learning_images_share_one_retention_rule(client):
    _, _, buyer, _ = manual_order(client)
    campus, ticket, solution = [
        upload(client, ROOT + "/image", buyer, biz=kind).json()["data"]["key"]
        for kind in ("school", "mistake", "mistake")
    ]
    assert client.post(
        "/api/v1/schools",
        headers=buyer,
        json={
            "key": "xjtu",
            "name": "西安交通大学",
            "logo_key": campus,
            "album_keys": [campus],
        },
    ).is_success
    assert client.post(
        "/api/v1/support/tickets",
        headers=buyer,
        json={
            "category": "learning",
            "subject": "错题附件",
            "description": "请确认已收到这份学习资料",
            "attachment_keys": [ticket],
        },
    ).is_success
    command = {
        "operationId": "retain-mistake-image",
        "changes": [
            {
                "id": "academic",
                "expectedRevision": 0,
                "record": {
                    "id": "academic",
                    "type": "mistake",
                    "answerImages": [solution],
                },
            }
        ],
    }
    assert client.post("/api/v1/sync/commands", headers=buyer, json=command).is_success
    age(client, campus, ticket, solution)
    assert client.post(ROOT + "/reclaim", headers=buyer).json()["data"]["deleted"] == 0
    for key in (campus, ticket, solution):
        assert client.delete(ROOT, headers=buyer, params={"key": key}).status_code == 409
        assert view(client, buyer, key).is_success


@pytest.mark.parametrize("action", ["delete", "reclaim"])
def test_audit_rollback_cannot_remove_live_bytes(client, tmp_path, action):
    from fastapi.testclient import TestClient

    from app.services.backup import create_backup

    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    key = upload(client, ROOT + "/image", admin, biz="proof").json()["data"]["key"]
    age(client, key)
    before = view(client, admin, key)
    assert before.is_success
    # Reject the real audit INSERT in the disposable fixture database.
    with client.app.state.engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.exec_driver_sql(
                "ALTER TABLE audit_logs ADD CONSTRAINT fail_audit "
                "CHECK (action NOT IN ('image.reclaim','image.delete'))"
            )
        else:
            conn.exec_driver_sql(
                "CREATE TRIGGER fail_audit BEFORE INSERT ON audit_logs "
                "WHEN NEW.action IN ('image.reclaim','image.delete') "
                "BEGIN SELECT RAISE(ABORT, 'synthetic audit write failed'); END;"
            )
    probe = TestClient(client.app, raise_server_exceptions=False)
    result = (
        probe.post(ROOT + "/reclaim", headers=admin)
        if action == "reclaim"
        else probe.delete(ROOT, headers=admin, params={"key": key})
    )
    assert result.status_code == 500
    with client.app.state.session_factory() as db:
        row = db.scalar(select(Attachment).where(Attachment.object_key == key))
        assert row is not None and row.deleted_at is None
    after = view(client, admin, key)
    assert after.is_success and after.content == before.content
    # The file snapshot tool supports SQLite only.
    if client.app.state.settings.is_sqlite:
        create_backup(client.app.state.settings, tmp_path / "verified", verify_restore=True)


def test_interrupted_purge_rejects_late_reference_until_maintenance(client, monkeypatch):
    from fastapi.testclient import TestClient

    _, _, buyer, _ = manual_order(client)
    key = upload(client, ROOT + "/image", buyer, biz="mistake").json()["data"]["key"]
    state = client.app.state
    path = state.settings.image_directory / key

    def interrupt(*_args, **_kwargs):
        raise RuntimeError("interrupted after audit commit")

    with monkeypatch.context() as patch:
        patch.setattr(attachments, "purge_marked", interrupt)
        probe = TestClient(client.app, raise_server_exceptions=False)
        assert probe.delete(ROOT, headers=buyer, params={"key": key}).status_code == 500
    assert path.is_file()
    assert view(client, buyer, key).status_code == 404
    result = client.post(
        "/api/v1/sync/commands",
        headers=buyer,
        json={
            "operationId": "late-reference",
            "changes": [
                {
                    "id": "late",
                    "expectedRevision": 0,
                    "record": {
                        "id": "late",
                        "type": "mistake",
                        "images": [key],
                    },
                }
            ],
        },
    )
    assert result.status_code == 400
    assert attachments.purge_deleted_attachments(state.session_factory, state.settings) == 1
    assert not path.exists()


def test_avatar_rotation_keeps_existing_ticket_reference(client):
    _, _, buyer, _ = manual_order(client)
    key = upload(client, ROOT + "/avatar", buyer).json()["data"]["key"]
    assert client.post(
        "/api/v1/support/tickets",
        headers=buyer,
        json={
            "category": "learning",
            "subject": "更换头像",
            "description": "请核对此前上传的头像",
            "attachment_keys": [key],
        },
    ).is_success
    assert upload(client, ROOT + "/avatar", buyer).is_success
    assert client.delete(ROOT, headers=buyer, params={"key": key}).status_code == 409
    state = client.app.state
    assert attachments.purge_deleted_attachments(state.session_factory, state.settings) == 0
    assert view(client, buyer, key).is_success


def test_maintenance_skips_referenced_tombstones_without_starving_later_rows(client):
    _, _, buyer, url = manual_order(client)
    proof, first, second = [
        upload(client, ROOT + "/image", buyer, biz="proof").json()["data"]["key"] for _ in range(3)
    ]
    assert client.post(url + "/proof", headers=buyer, json={"proof_keys": [proof]}).is_success
    state = client.app.state
    # Simulate an old tombstone still referenced by an order, followed by two retries.
    query = select(Attachment).where(Attachment.object_key.in_([proof, first, second]))
    with state.session_factory() as db:
        for row in db.scalars(query):
            attachments.mark_deleted(row)
        db.commit()
    for expected in ({proof, second}, {proof}):
        assert (
            attachments.purge_deleted_attachments(state.session_factory, state.settings, limit=1)
            == 1
        )
        with state.session_factory() as db:
            assert {row.object_key for row in db.scalars(query)} == expected


def test_campaign_images_require_shared_assets(client):
    token = login(client, "admin@test.com", "Admin2028")["access_token"]
    admin = h(token)
    private = upload(client, ROOT + "/image", admin, biz="mistake").json()["data"]["key"]
    public = upload_ops(client, token)
    payload = {"code": "campaign-pictures", "title": "复习活动", "banner_key": public}
    for invalid in (private, "ops/missing.jpg"):
        response = client.post(CAMPAIGNS, headers=admin, json={**payload, "cover_key": invalid})
        assert response.status_code == 400
    campaign = create_campaign(client, admin, **payload, cover_key=public)
    path = f"{CAMPAIGNS}/{campaign['id']}"
    rejected = client.patch(path, headers=admin, json={"banner_key": private, "title": "未保存"})
    assert rejected.status_code == 400
    published = publish(client, admin, campaign["id"])
    assert published["title"] == payload["title"]
    assert published["banner_key"] == published["cover_key"] == public
    assert client.patch(path, headers=admin, json={"cover_key": ""}).is_success


def test_legacy_campaign_images_survive_cleanup_until_replaced(client, retention_store):
    token = login(client, "admin@test.com", "Admin2028")["access_token"]
    admin = h(token)
    owner = h(member(client, admin)["access_token"])
    cover, banner, orphan = [
        upload(client, ROOT + "/image", owner, biz="mistake").json()["data"]["key"]
        for _ in range(3)
    ]
    campaign = create_campaign(client, admin)
    path = f"{CAMPAIGNS}/{campaign['id']}"
    # Previous versions accepted non-ops keys. Preserve their bytes without
    # changing ownership or making them readable as public material.
    with client.app.state.session_factory() as db:
        row = db.get(MarketingCampaign, campaign["id"])
        row.cover_key, row.banner_key = cover, banner
        db.commit()
    age(client, cover, banner, orphan)
    before = {key: (retention_store / key).read_bytes() for key in (cover, banner)}
    for key in before:
        assert client.delete(ROOT, headers=owner, params={"key": key}).status_code == 409
    assert client.post(ROOT + "/reclaim", headers=owner).json()["data"]["deleted"] == 1
    assert not (retention_store / orphan).exists()
    for key, content in before.items():
        assert content and view(client, owner, key).content == content
        assert view(client, admin, key).status_code == 404
    assert (
        client.post(path + "/status", headers=admin, json={"status": "published"}).status_code
        == 400
    )
    replacement = upload_ops(client, token)
    assert client.patch(
        path,
        headers=admin,
        json={"cover_key": replacement, "banner_key": "", "status": "published"},
    ).is_success
    assert client.post(ROOT + "/reclaim", headers=owner).json()["data"]["deleted"] == 2
    assert all(not (retention_store / key).exists() for key in before)
    assert view(client, owner, replacement).is_success


def test_published_campaign_hides_legacy_images_without_changing_ownership(client, retention_store):
    token = login(client, "admin@test.com", "Admin2028")["access_token"]
    admin = h(token)
    reader = h(member(client, admin)["access_token"])
    private = upload(client, ROOT + "/image", admin, biz="mistake").json()["data"]["key"]
    public = upload_ops(client, token)
    deleted = upload_ops(client, token)
    with client.app.state.session_factory() as db:
        attachments.mark_deleted(
            db.scalar(select(Attachment).where(Attachment.object_key == deleted))
        )
        db.commit()
    campaign = create_campaign(client, admin, banner_key=public)
    other = create_campaign(client, admin, code="other_images")
    for item in (campaign, other):
        publish(client, admin, item["id"])
    with client.app.state.session_factory() as db:
        db.get(MarketingCampaign, campaign["id"]).cover_key = private
        row = db.get(MarketingCampaign, other["id"])
        row.cover_key, row.banner_key = deleted, "ops/missing.jpg"
        db.commit()

    def listed(headers, **params):
        response = client.get("/api/v1/marketing/campaigns", headers=headers, params=params)
        assert response.is_success
        return {item["id"]: item for item in response.json()["data"]}

    for headers in (reader, admin):
        items = listed(headers, placement="activity")
        first = items[campaign["id"]]
        assert first["cover_key"] == "" and first["banner_key"] == public
        assert "unavailable_images" not in first and first["eligible"]
        assert listed(headers, campaign_id=campaign["id"]) == {campaign["id"]: first}
        second = items[other["id"]]
        assert second["cover_key"] == second["banner_key"] == ""
    assert view(client, reader, private).status_code == 404
    assert view(client, admin, private).is_success
    assert view(client, reader, public).is_success
    rows = {r["id"]: r for r in client.get(CAMPAIGNS, headers=admin).json()["data"]}
    assert rows[campaign["id"]]["unavailable_images"] == ["cover_key"]
    assert rows[campaign["id"]]["cover_key"] == ""
    assert rows[other["id"]]["unavailable_images"] == ["cover_key", "banner_key"]
    path = f"{CAMPAIGNS}/{campaign['id']}"
    edit = client.patch(path, headers=admin, json={"title": "保留原图引用"}).json()["data"]
    assert edit["cover_key"] == "" and edit["unavailable_images"] == ["cover_key"]
    with client.app.state.session_factory() as db:
        assert db.get(MarketingCampaign, campaign["id"]).cover_key == private
    updated = client.patch(path, headers=admin, json={"cover_key": public}).json()["data"]
    assert not updated.get("unavailable_images")
    assert listed(reader)[campaign["id"]]["cover_key"] == public
    assert view(client, admin, private).is_success


def test_reclaim_only_confirmed_images_still_unreferenced(client, retention_store):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    reader = h(member(client, admin)["access_token"])
    free, reserved, later = [
        upload(client, ROOT + "/image", admin, biz="mistake").json()["data"]["key"]
        for _ in range(3)
    ]
    foreign = upload(client, ROOT + "/image", reader, biz="mistake").json()["data"]["key"]
    age(client, free, reserved, foreign)
    assert "candidates" not in client.get(ROOT + "/storage", headers=admin).json()["data"]
    preview = client.get(ROOT + "/storage?include_candidates=true", headers=admin).json()["data"]
    assert {entry["key"] for entry in preview["candidates"]} == {free, reserved}
    assert sum(entry["size"] for entry in preview["candidates"]) == preview["orphan_bytes"]
    # One candidate has since been submitted and another just aged into the
    # grace cutoff. Neither the new orphan nor a different owner is approved.
    age(client, later)
    campaign = create_campaign(client, admin)
    with client.app.state.session_factory() as db:
        db.get(MarketingCampaign, campaign["id"]).cover_key = reserved
        db.commit()
    endpoint = ROOT + "/reclaim-selected"
    assert client.post(endpoint, headers=admin, json=[]).status_code == 400
    request = [free, foreign, reserved, free]
    result = client.post(endpoint, headers=admin, json=request).json()["data"]
    assert result["deleted"] == 1 and result["failed"] == 0
    assert client.post(endpoint, headers=admin, json=request).json()["data"]["deleted"] == 0
    assert not (retention_store / free).exists()
    for key in (reserved, foreign, later):
        assert (retention_store / key).is_file()


def test_cross_owner_legacy_references_and_restore(client, retention_store, tmp_path):
    from urllib.parse import quote

    from app.models import (
        Audit,
        CommerceManualOrder,
        HelpArticle,
        HelpArticleRevision,
        OperationContact,
        SiteThemeVersion,
    )
    from app.services.backup import create_backup, verify_and_restore

    _, admin, buyer, _ = manual_order(client)
    state = client.app.state
    current, history, inline, contact, snapshot, hero, orphan = [
        upload(client, ROOT + "/image", buyer, biz="mistake").json()["data"]["key"]
        for _ in range(7)
    ]
    category = client.post(
        "/api/v1/admin/help/categories", headers=admin, json={"name": "旧版", "slug": "old"}
    ).json()["data"]["id"]
    path = "/api/v1/admin/help/articles"
    payload = {
        "category_id": category,
        "title": "旧版文章",
        "slug": "old-article",
        "content": "旧内容",
        "content_format": "html",
    }
    article = client.post(path, headers=admin, json=payload).json()["data"]["id"]

    def url(key):
        return "/api/v1/attachments/view?key=" + quote(key, safe="")

    # Old data can reference non-ops objects uploaded by somebody else.
    with state.session_factory.begin() as db:
        db.get(HelpArticle, article).image_keys = [current]
        revision = db.scalar(
            select(HelpArticleRevision).where(HelpArticleRevision.article_id == article)
        )
        revision.image_keys = [history]
        revision.content = f'<img src="{url(inline)}">'
        db.scalar(select(OperationContact)).qr_key = contact
        db.scalar(select(CommerceManualOrder)).contact_snapshot = [{"qr_key": snapshot}]
        db.add(
            SiteThemeVersion(
                version=1, status="archived", name="old", config={"hero_image_url": url(hero)}
            )
        )
    retained = [current, history, inline, contact, snapshot, hero]
    age(client, *retained, orphan)
    before = {key: (retention_store / key).read_bytes() for key in retained}
    preview = client.get(ROOT + "/storage?include_candidates=true", headers=buyer).json()["data"]
    assert [item["key"] for item in preview["candidates"]] == [orphan]
    for key in retained:
        assert client.delete(ROOT, headers=buyer, params={"key": key}).status_code == 409
        assert view(client, admin, key).status_code == 404
    assert client.post(ROOT + "/reclaim", headers=buyer).json()["data"]["deleted"] == 1
    assert not (retention_store / orphan).exists()
    with state.session_factory.begin() as db:
        assert (
            db.scalar(select(Audit.detail).where(Audit.action == "image.reclaim"))
            == "marked 1 items"
        )
        assert db.scalar(select(Audit.id).where(Audit.action == "image.delete")) is None
        for row in db.scalars(select(Attachment).where(Attachment.object_key.in_(retained))):
            attachments.mark_deleted(row)
    assert attachments.purge_deleted_attachments(state.session_factory, state.settings) == 0
    for key in retained:
        assert (retention_store / key).read_bytes() == before[key]
        assert view(client, buyer, key).status_code == 404
    if state.settings.is_sqlite and state.settings.image_storage == "local":
        archive = create_backup(state.settings, tmp_path / "backups", verify_restore=True)
        restored = tmp_path / "restored"
        verify_and_restore(archive, restored)
        for key in retained:
            assert (restored / "uploads" / key).read_bytes() == before[key]
        (retention_store / history).unlink()
        with pytest.raises(ValueError, match="本地附件"):
            create_backup(state.settings, tmp_path / "backups")


def test_shared_content_rejects_private_or_missing_images(client):
    token, admin, buyer, _ = manual_order(client)
    key = upload(client, ROOT + "/image", buyer, biz="mistake").json()["data"]["key"]
    public = upload_ops(client, token)
    contacts = "/api/v1/admin/operation/contacts"
    body = {"channel": "wechat_qr", "name": "客服", "qr_key": key}
    assert client.post(contacts, headers=admin, json=body).status_code == 400
    created = client.post(contacts, headers=admin, json={**body, "qr_key": public}).json()["data"]
    category = client.post(
        "/api/v1/admin/help/categories", headers=admin, json={"name": "指南", "slug": "guide"}
    ).json()["data"]["id"]
    for invalid in (key, "ops/1/" + "f" * 32 + ".jpg"):
        update = client.patch(
            f"{contacts}/{created['id']}", headers=admin, json={"qr_key": invalid}
        )
        assert update.status_code == 400
        payload = {
            "category_id": category,
            "title": "使用指南",
            "slug": "usage",
            "content": f'<img src="/api/v1/attachments/view?key={invalid}">',
            "content_format": "html",
        }
        assert (
            client.post("/api/v1/admin/help/articles", headers=admin, json=payload).status_code
            == 400
        )
    assert view(client, buyer, public).is_success
