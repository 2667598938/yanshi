"""Local image comparison and a synthetic OCR response. No model traffic or settlement."""

import os
from pathlib import Path

from starlette.responses import FileResponse

from app.tests.mistake_images_browser_check import picture
from app.tests.postgres_room_browser_check import local_site
from app.tests.test_room_sharing import account, admin


def test_proofread_screenshot_before_applying(client):
    from playwright.sync_api import expect, sync_playwright

    _, me = account(client, admin(client), 1)
    assert client.put("/api/v1/users/me", headers=me, json={"onboarding_state": "done"}).is_success
    assert not client.get("/api/v1/ai/enabled", headers=me).json()["data"]["model_vision"]
    denied = client.post(
        "/api/v1/ai/mistake-extract", headers=me, json={"image_key": "ai/fixture.jpg"}
    )
    assert denied.status_code == 409 and denied.json()["code"] == 40920

    @client.app.get("/mistakes")
    def mistakes():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

    calls = []
    errors = []
    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("MISTAKE_CHROMIUM"))
        ctx = browser.new_context(
            viewport={"width": 390, "height": 844},
            has_touch=True,
            locale="zh-CN",
            service_workers="block",
        )
        ctx.route(
            "**/*",
            lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort(),
        )
        assert ctx.request.post(
            origin + "/api/v1/auth/login",
            data={"email": "circle-1@test.com", "password": "Circle2026!"},
        ).ok
        page = ctx.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(15000)

        def respond(route, data):
            route.fulfill(json={"code": 0, "message": "ok", "data": data})

        def stub(name, data):
            def reply(route):
                calls.append(name)
                respond(route, data)

            return reply

        try:
            page.goto(origin + "/mistakes", wait_until="domcontentloaded")
            page.locator(".fab-add").click()
            page.locator(".mk-main-card").wait_for()
            expect(page.locator(".capture")).to_have_count(0)
            ctx.set_offline(True)
            page.get_by_label("选择题目图").set_input_files(picture(640))
            page.get_by_role("button", name="查看题目图 1").click()
            page.get_by_role("button", name="放大两倍").click()
            assert page.locator(".canvas.zoomed").evaluate(
                "(e) => e.scrollWidth >= 1.9 * e.clientWidth"
            )
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_role("button", name="收起图片").click()
            page.get_by_role("button", name="移除题目图 1").click()
            page.locator(".back-btn").click()
            page.locator(".fab-add").wait_for()
            ctx.set_offline(False)

            # Only these explicitly intercepted responses enable this isolated UI fixture.
            api = origin + "/api/v1"
            page.route(
                api + "/ai/enabled",
                lambda r: respond(r, {"enabled": True, "vision": True, "model_vision": True}),
            )
            page.route(api + "/attachments/image?biz=ai", stub("upload", {"key": "ai/fixture.jpg"}))
            page.route(api + "/attachments?key=*", stub("cleanup", {}))
            page.route(
                api + "/ai/mistake-extract",
                stub("ocr", {"content": "x+1［无法识别］<i>题</i>", "reason": "method"}),
            )
            page.locator(".fab-add").click()
            question = page.locator('textarea[placeholder^="题目"]')
            question.fill("手写题干")
            page.get_by_role("button", name="审题错误", exact=True).click()
            page.locator(".capture input[type=file]").set_input_files(picture(720))
            expect(page.locator(".capture .preview img")).to_have_js_property("naturalWidth", 720)
            assert not calls
            page.get_by_role("button", name="开始识别", exact=True).click()
            draft = page.get_by_label("核对识别题干")
            expect(draft).to_have_value("x+1［无法识别］<i>题</i>")
            expect(page.locator(".capture .result i")).to_have_count(0)
            draft.fill("求 x−1 的平方")
            expect(question).to_have_value("手写题干")
            page.get_by_role("button", name="添加为题目图").click()
            expect(page.get_by_role("button", name="已添加为题目图")).to_be_disabled()
            expect(page.locator('.mistake-images[aria-label="题目图"] img')).to_have_count(1)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_role("button", name="替换现有题干").click()
            expect(question).to_have_value("求 x−1 的平方")
            expect(page.locator(".pill.active", has_text="审题错误")).to_have_count(1)
            assert calls == ["upload", "ocr", "cleanup"]
            assert errors == []
        finally:
            browser.close()
