"""Opt-in offline-to-cloud checks for the built mistake editor with synthetic images."""

import base64
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import select
from starlette.responses import FileResponse

from app.models import Attachment, LearningRecord
from app.tests.conftest import login
from app.tests.image_samples import solid
from app.tests.postgres_room_browser_check import local_site
from app.tests.test_attachment_retention import age
from app.tests.test_room_sharing import account, admin
from app.tests.test_sync import op_id, send, task


def picture(width):
    buffer = solid(width, 60, (width, 55, 190)).pngsave_buffer()
    return {"name": "note.png", "mimeType": "image/png", "buffer": buffer}


def image_user(client, owner):
    credentials = {
        "email": f"images-{secrets.token_hex(6)}@example.com",
        "password": secrets.token_urlsafe(16) + "Q7a!",
    }
    user = client.post(
        "/api/v1/admin/members", headers=owner, json={**credentials, "nickname": "图片测试"}
    )
    assert user.is_success
    me = {"Authorization": "Bearer " + login(client, **credentials)["access_token"]}
    assert client.put("/api/v1/users/me", headers=me, json={"onboarding_state": "done"}).is_success
    return user.json()["data"]["id"], me, credentials


def test_mistake_images_across_devices(client):
    from playwright.sync_api import expect, sync_playwright

    owner = admin(client)
    uid, me, credentials = image_user(client, owner)
    _, other = account(client, owner, 2)

    @client.app.get("/ai")
    @client.app.get("/mistakes")
    def mistakes():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

    def records():
        with client.app.state.session_factory() as db:
            bodies = db.scalars(
                select(LearningRecord.body).where(
                    LearningRecord.user_id == uid, LearningRecord.deleted == 0
                )
            ).all()
        return [row for row in map(json.loads, bodies) if row["type"] == "mistake"]

    def synced(page, text):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            for row in records():
                if row["content"] == text:
                    return row
            page.wait_for_timeout(100)
        raise AssertionError("No complete mistake reached the server")

    def detail(page, text, widths):
        page.locator(".mk-card").filter(has_text=text).click()
        panel = page.locator(".mistake-detail-mask")
        groups = panel.locator(".dk-imgs")
        expect(groups).to_have_count(1)
        expect(groups.first.locator("img")).to_have_count(2)
        for i, w in enumerate(widths):
            expect(groups.first.locator("img").nth(i)).to_have_js_property("naturalWidth", w)
        expect(panel.locator(".dk-block")).to_have_count(0)
        panel.get_by_text("先独立尝试，再查看思路与解析").click()
        expect(panel.locator(".dk-text")).to_have_text(["分部积分", "代入上下限"])
        expect(groups).to_have_count(2)
        expect(groups.last.locator("img")).to_have_js_property("naturalWidth", 123)
        return panel

    errors = []
    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("MISTAKE_CHROMIUM"))

        def device(width):
            ctx = browser.new_context(
                viewport={"width": width, "height": 860},
                has_touch=width < 500,
                locale="zh-CN",
                service_workers="block",
            )
            ctx.route(
                "**/*",
                lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort(),
            )
            assert ctx.request.post(origin + "/api/v1/auth/login", data=credentials).ok
            p = ctx.new_page()
            p.on("pageerror", lambda error: errors.append(str(error)))
            p.set_default_timeout(15000)
            p.goto(origin + "/mistakes", wait_until="domcontentloaded")
            p.locator(".fab-add").wait_for()
            return p

        try:
            small = device(390)
            small.locator(".fab-add").click()
            small.locator(".mk-main-card").wait_for()
            small.context.set_offline(True)
            expect(small.locator(".offline-bar")).to_be_visible()
            original = "图片同步测试002"
            small.locator('textarea[placeholder^="题目"]').fill(original)
            small.get_by_role("button", name="真题", exact=True).click()
            question = '.mistake-images[aria-label="题目图"]'
            expect(small.locator(question + " .camera")).to_be_visible()
            small.locator(question + " input[multiple]").set_input_files(
                [picture(101), picture(112)]
            )
            expect(small.locator(question + " img")).to_have_count(2)
            small.locator("details.advanced summary").click()
            small.locator('textarea[placeholder^="这道题"]').fill("分部积分")
            analysis = small.locator('textarea[placeholder^="标准答案"]')
            analysis.fill("代入上下限")
            analysis.evaluate(
                """(target, data) => {
                const dt = new DataTransfer()
                const bytes = Uint8Array.from(atob(data), s => s.charCodeAt(0))
                dt.items.add(new File([bytes], 'paste.png', { type: 'image/png' }))
                target.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }))
            }""",
                base64.b64encode(picture(123)["buffer"]).decode(),
            )
            expect(small.locator('.mistake-images[aria-label="解析图"] img')).to_have_count(1)
            assert small.evaluate("document.documentElement.scrollWidth <= innerWidth")
            # Leaving the offline editor must not commit, request AI, or lose either group.
            expect(small.get_by_text("草稿已存到本机", exact=False)).to_be_visible()
            small.locator(".back-btn").click()
            expect(small.locator(".mk-card")).to_have_count(0)
            small.locator(".fab-add").click()
            expect(small.locator('textarea[placeholder^="题目"]')).to_have_value("")
            small.get_by_role("button", name="继续填写", exact=True).click()
            expect(small.locator('textarea[placeholder^="题目"]')).to_have_value(original)
            expect(small.locator(question + " img")).to_have_count(2)
            expect(small.locator('.mistake-images[aria-label="解析图"] img')).to_have_count(1)
            expect(analysis).to_have_value("代入上下限")
            assert records() == []
            assert small.evaluate("document.documentElement.scrollWidth <= innerWidth")
            small.locator(".mk-save-bar button").click()
            detail(small, original, [101, 112])
            small.get_by_role("button", name="关闭错题详情").click()
            small.locator(".fab-add").click()
            expect(small.locator(".mk-main-card")).to_be_visible()
            expect(small.locator(".draft-restore")).to_have_count(0)
            small.locator(".back-btn").click()
            assert records() == []
            lost = []

            def drop_receipt(route):
                # The server has stored and committed the image. Only its response is lost.
                response = route.fetch()
                assert response.ok and "mistake_slot" not in route.request.url
                lost.append(response.json()["data"]["key"])
                route.abort()

            small.route("**/api/v1/attachments/image?biz=mistake", drop_receipt, times=1)
            small.context.set_offline(False)
            deadline = time.monotonic() + 15
            while not lost and time.monotonic() < deadline:
                small.wait_for_timeout(100)
            assert len(lost) == 1
            # Foregrounding the tab triggers another sync, even if the failed one is still busy.
            small.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            first = synced(small, original)
            assert first["images"][0] == lost[0]
            with client.app.state.session_factory() as db:
                stored = db.scalars(
                    select(Attachment.object_key).where(
                        Attachment.uploader_id == uid, Attachment.biz_type == "mistake"
                    )
                ).all()
                assert sorted(stored) == sorted(first["images"] + first["answerImages"])
            assert first["tags"] == ["真题"]
            assert len(first["images"]) == 2 and len(first["answerImages"]) == 1
            assert len(set(first["images"] + first["answerImages"])) == 3

            desktop = device(1280)
            panel = detail(desktop, original, [101, 112])
            panel.locator(".ra-btn").first.click()
            changed = "图片同步修改003"
            desktop.locator('textarea[placeholder^="题目"]').fill(changed)
            desktop.get_by_role("button", name="移除题目图 1").click()
            desktop.locator(question + " input[multiple]").set_input_files(picture(134))
            expect(desktop.locator(question + " img")).to_have_count(2)
            desktop.locator(".mk-save-bar button").click()
            second = synced(desktop, changed)
            assert second["images"][0] == first["images"][1]
            assert second["images"][1] not in first["images"] + first["answerImages"]
            assert second["answerImages"] == first["answerImages"]
            assert len(records()) == 1
            fresh = device(375)
            detail(fresh, changed, [112, 134])
            for key in set(first["images"] + second["images"] + second["answerImages"]):
                assert (
                    client.get(
                        "/api/v1/attachments/view", params={"key": key}, headers=other
                    ).status_code
                    == 404
                )
            fresh.get_by_role("button", name="关闭错题详情").click()
            fresh.locator(".fab-add").click()
            fresh.locator(question + " input[capture]").set_input_files(picture(145))
            expect(fresh.locator(question + " img")).to_have_js_property("naturalWidth", 145)
            fresh.locator(".mk-save-bar button").click()
            expect(fresh.locator(".mk-card")).to_have_count(2)
            photo = synced(fresh, "")
            assert len(photo["images"]) == 1 and photo["answerImages"] == []
            desktop.reload(wait_until="domcontentloaded")
            only = desktop.get_by_role("button", name="复习错题：图片错题", exact=True)
            expect(only.locator("img")).to_have_js_property("naturalWidth", 145, timeout=15000)

            # A draft from this tab must not replace the incoming prompt or borrow its images.
            session_key = f"yanshi:ai-draft-text:{uid}"
            desktop.evaluate("key => sessionStorage.setItem(key, '原来的问题')", session_key)
            detail(desktop, changed, [112, 134])
            explain = desktop.get_by_role("button", name="让 AI 讲讲这道题")
            explain.click()
            desktop.get_by_test_id("confirm-cancel").click()
            assert (
                desktop.evaluate("key => sessionStorage.getItem(key)", session_key) == "原来的问题"
            )
            expect(desktop.locator(".dk-content")).to_have_text(changed)
            explain.click()
            desktop.get_by_test_id("confirm-ok").click()
            prompt = (
                f"请讲解这道错题的考点、解题思路和易错点。\n题目：{changed}\n"
                "我的思路：分部积分\n已有解析：代入上下限"
            )

            def check_draft(page):
                expect(page.locator(".composer textarea")).to_have_value(prompt, timeout=15000)
                images = page.locator(".pending-images img")
                expect(images).to_have_count(3)
                for index, width in enumerate([112, 134, 123]):
                    expect(images.nth(index)).to_have_js_property("naturalWidth", width)

            check_draft(desktop)
            # A deleted task can share an ID with the local-only unsent AI draft.
            key = "ai:draft"
            for revision, body in enumerate([task(key), None]):
                change = {"id": key, "expectedRevision": revision, "record": body}
                assert send(client, me, op_id(), [change]).is_success
            snapshot = client.get("/api/v1/sync/records", headers=me).json()["data"]
            assert {"id": key, "record": None, "revision": 2} in snapshot["records"]
            # A subsequent request with a newer cursor proves the deletion page committed.
            for _ in range(5):
                with desktop.expect_request("**/api/v1/sync/records*") as observed:
                    desktop.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
                query = parse_qs(urlsplit(observed.value.url).query)
                if int(query.get("since", ["-1"])[0]) >= snapshot["cursor"]:
                    break
            else:
                raise AssertionError("Did not consume the task deletion")
            # Fresh tab has neither the old composer state nor its sessionStorage.
            reopened = desktop.context.new_page()
            reopened.on("pageerror", lambda error: errors.append(str(error)))
            reopened.goto(origin + "/ai", wait_until="domcontentloaded")
            check_draft(reopened)
            assert not errors, errors
        finally:
            browser.close()


def test_reclaim_while_another_device_is_offline(client):
    check_reclaim(client, from_backup=False)


def test_backup_restores_both_images_after_reclaim(client):
    check_reclaim(client, from_backup=True)


def check_reclaim(client, *, from_backup):
    from playwright.sync_api import expect, sync_playwright

    uid, _, credentials = image_user(client, admin(client))

    @client.app.get("/me/data")
    @client.app.get("/mistakes")
    def page():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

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

        def device(path):
            ctx = browser.new_context(locale="zh-CN", service_workers="block")
            ctx.route(
                "**/*",
                lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort(),
            )
            assert ctx.request.post(origin + "/api/v1/auth/login", data=credentials).ok
            p = ctx.new_page()
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.set_default_timeout(20000)
            p.goto(origin + path, wait_until="domcontentloaded")
            return p

        try:
            a = device("/mistakes")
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
                        lost.append(record)
                        route.abort("internetdisconnected")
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
            age(client, *old)
            b = device("/me/data")
            b.get_by_text("图片空间与回收", exact=True).click()
            b.get_by_role("button", name="回收 2 张未引用图片").click()
            with b.expect_response("**/api/v1/attachments/reclaim-selected") as result:
                b.get_by_role("button", name="确认回收", exact=True).click()
            assert result.value.json()["data"]["deleted"] == 2
            print("B reclaimed both 25h-old images before the rejected command reached the server")
            if from_backup:
                resumed = device("/me/data")
                resumed.locator('input[accept*="json"]').set_input_files(
                    {"name": "restore.json", "mimeType": "application/json", "buffer": backup}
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
            assert len(records()) == 1, "Reopened device failed to rebind the local originals"
            saved = records()[0]
            assert len(saved["images"]) == len(saved["answerImages"]) == 1
            assert set(old).isdisjoint(saved["images"] + saved["answerImages"])
            fresh = device("/mistakes")
            fresh.locator(".mk-card").click()
            expect(fresh.locator(".dk-imgs img")).to_have_js_property("naturalWidth", 101)
            fresh.get_by_text("先独立尝试，再查看思路与解析").click()
            expect(fresh.locator(".dk-imgs img").nth(1)).to_have_js_property("naturalWidth", 123)
            assert not errors, errors
        finally:
            browser.close()
