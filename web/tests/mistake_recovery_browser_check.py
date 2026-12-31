"""Offline mistake image recovery against a disposable local API.

Build web/dist, then from server with the browser test requirements installed:
python -m pytest -q ../web/tests/mistake_recovery_browser_check.py
Set MISTAKE_CHROMIUM for a local executable. On a combined #438 checkout set
MISTAKE_REQUIRE_PENDING=1 to require the new pending-slot contract explicitly.
"""

import json
import os
import re
import secrets
import time
from pathlib import Path

from app.models import Attachment, LearningRecord
from app.tests.conftest import login
from app.tests.mistake_images_browser_check import picture
from app.tests.postgres_room_browser_check import local_site
from app.tests.test_attachment_retention import age
from app.tests.test_room_sharing import admin
from sqlalchemy import select
from starlette.responses import FileResponse

pytest_plugins = ["app.tests.conftest"]


def image_user(client, owner):
    credentials = {
        "email": f"images-{secrets.token_hex(6)}@example.com",
        "password": secrets.token_urlsafe(16) + "Q7a!",
    }
    user = client.post(
        "/api/v1/admin/members",
        headers=owner,
        json={**credentials, "nickname": "图片测试"},
    )
    assert user.is_success
    me = {"Authorization": "Bearer " + login(client, **credentials)["access_token"]}
    assert client.put(
        "/api/v1/users/me", headers=me, json={"onboarding_state": "done"}
    ).is_success
    return user.json()["data"]["id"], credentials


def test_reclaim_while_another_device_is_offline(client):
    check_reclaim(client, from_backup=False)


def test_backup_restores_both_images_after_reclaim(client):
    check_reclaim(client, from_backup=True)


def test_current_slot_survives_cross_device_cleanup(client):
    check_reclaim(client, from_backup=False, current_slot=True)


def check_reclaim(client, *, from_backup, current_slot=False):
    from playwright.sync_api import expect, sync_playwright

    protected = current_slot and hasattr(Attachment, "mistake_pending")
    if current_slot and os.getenv("MISTAKE_REQUIRE_PENDING") == "1":
        assert protected, "Missing pending-slot schema"
    uid, credentials = image_user(client, admin(client))

    @client.app.get("/me/data")
    @client.app.get("/mistakes")
    def page():
        return FileResponse(Path(__file__).resolve().parents[1] / "dist/index.html")

    def records():
        with client.app.state.session_factory() as db:
            rows = db.scalars(
                select(LearningRecord.body).where(
                    LearningRecord.user_id == uid, LearningRecord.deleted == 0
                )
            )
            return [r for r in map(json.loads, rows) if r.get("type") == "mistake"]

    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("MISTAKE_CHROMIUM"))
        errors = []

        def device(path, width=1280):
            ctx = browser.new_context(
                locale="zh-CN",
                service_workers="block",
                viewport={"width": width, "height": 844},
            )
            ctx.route(re.compile(rf"^(?!{re.escape(origin)}/)"), lambda r: r.abort())
            assert ctx.request.post(origin + "/api/v1/auth/login", data=credentials).ok
            p = ctx.new_page()
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.set_default_timeout(20000)
            p.goto(origin + path, wait_until="domcontentloaded")
            return p

        try:
            a = device("/mistakes")
            if not current_slot:
                # Legacy transport omits the stable slot on the initial upload.
                a.evaluate("""() => {
                    const append = FormData.prototype.append
                    FormData.prototype.append = function (name, ...args) {
                        if (name !== 'mistake_slot') return append.call(this, name, ...args)
                    }
                }""")
            a.locator(".fab-add").click()
            a.locator('textarea[placeholder^="题目"]').fill("离线重连")
            a.locator("details.advanced summary").click()
            for label, width in [("题目图", 101), ("解析图", 123)]:
                group = a.locator(f'.mistake-images[aria-label="{label}"]')
                group.locator("input[multiple]").set_input_files(picture(width))
                expect(group.locator("img")).to_have_js_property("naturalWidth", width)
            lost = []

            def interrupt(route):
                body = route.request.post_data_json
                for change in body["changes"]:
                    record = change.get("record") or {}
                    if record.get("type") == "mistake":
                        route.abort("internetdisconnected")
                        lost.append(record)
                        return
                route.continue_()

            a.route("**/api/v1/sync/commands", interrupt)
            a.locator(".mk-save-bar button").click()
            deadline = time.monotonic() + 20
            while not lost and time.monotonic() < deadline:
                a.wait_for_timeout(100)
            assert lost and not records()
            old = lost[0]["images"] + lost[0]["answerImages"]
            assert len(set(old)) == 2
            ctx = a.context
            if from_backup:
                a.goto(origin + "/me/data", wait_until="domcontentloaded")
                with a.expect_download() as download:
                    a.get_by_text("导出个人学习备份（JSON）", exact=True).click()
                backup = download.value.path().read_bytes()
                assert not records()
                ctx.close()
            else:
                a.close()
            with client.app.state.session_factory() as db:
                originals = db.scalars(
                    select(Attachment).where(Attachment.object_key.in_(old))
                ).all()
                assert len(originals) == 2
                assert all(
                    bool(img.mistake_fingerprint) == current_slot for img in originals
                )
            age(client, *old)
            b = device("/me/data")
            with b.expect_request("**/api/v1/attachments/storage?*") as preview:
                b.get_by_text("图片空间与回收", exact=True).click()
            if protected:
                expect(b.get_by_text("本次可回收：0 张", exact=False)).to_be_visible()
                stale = b.context.request.post(
                    origin + "/api/v1/attachments/reclaim-selected",
                    data=old,
                    headers={
                        "Authorization": preview.value.header_value("authorization")
                    },
                )
                assert stale.ok and stale.json()["data"]["deleted"] == 0
                print(
                    "B could not reclaim either pending slot even with stale selection"
                )
            else:
                b.get_by_role("button", name="回收 2 张未引用图片").click()
                with b.expect_response(
                    "**/api/v1/attachments/reclaim-selected"
                ) as result:
                    b.get_by_role("button", name="确认回收", exact=True).click()
                assert result.value.json()["data"]["deleted"] == 2
                print(
                    "B reclaimed both 25h-old images before the rejected command reached the server"
                )
            if from_backup:
                resumed = device("/me/data")
                resumed.locator('input[accept*="json"]').set_input_files(
                    {
                        "name": "restore.json",
                        "mimeType": "application/json",
                        "buffer": backup,
                    }
                )
                resumed.get_by_role("button", name="合并恢复").click()
                expect(resumed.get_by_text("恢复研时备份", exact=True)).to_have_count(0)
            else:
                resumed = ctx.new_page()
                resumed.on("pageerror", lambda e: errors.append(str(e)))
                resumed.goto(origin + "/mistakes", wait_until="domcontentloaded")
                resumed.locator(".mk-card").wait_for(timeout=20000)
            resumed.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            deadline = time.monotonic() + 20
            while not records() and time.monotonic() < deadline:
                resumed.wait_for_timeout(150)
            assert len(records()) == 1, (
                "Reopened device failed to rebind the local originals"
            )
            saved = records()[0]
            assert len(saved["images"]) == len(saved["answerImages"]) == 1
            if protected:
                assert old == saved["images"] + saved["answerImages"]
            else:
                assert set(old).isdisjoint(saved["images"] + saved["answerImages"])
            fresh = device("/mistakes", width=390)
            expect(fresh.locator(".mk-card")).to_have_count(1, timeout=20000)
            fresh.reload(wait_until="domcontentloaded")
            expect(fresh.locator(".mk-card")).to_have_count(1, timeout=20000)
            fresh.locator(".mk-card").click()
            expect(fresh.locator(".dk-imgs img")).to_have_js_property(
                "naturalWidth", 101
            )
            fresh.get_by_text("先独立尝试，再查看思路与解析").click()
            expect(fresh.locator(".dk-imgs img").nth(1)).to_have_js_property(
                "naturalWidth", 123
            )
            assert records() == [saved]
            assert not errors, errors
        finally:
            browser.close()
