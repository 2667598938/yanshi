"""Same-origin tabs share an account and IndexedDB, including reordered HTTP responses."""

import os
import re
import time
from pathlib import Path

from starlette.responses import FileResponse

from app.tests.postgres_room_browser_check import local_site
from app.tests.test_room_sharing import account, admin


def test_same_account_tabs_keep_offline_labels(client):
    from playwright.sync_api import expect, sync_playwright

    _, me = account(client, admin(client), 1)
    assert client.put("/api/v1/users/me", headers=me, json={"onboarding_state": "done"}).is_success
    base = "/api/v1/mistake/error-types"

    @client.app.get("/mistakes")
    @client.app.get("/error-types")
    def index():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

    errors = []
    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("MISTAKE_CHROMIUM"))
        ctx = browser.new_context(locale="zh-CN", service_workers="block")
        # Keep local requests out of the context handler, including requests
        # still in flight when the observer closes or an ACK is released.
        ctx.route(re.compile(rf"^(?!{re.escape(origin)}/)"), lambda route: route.abort())
        assert ctx.request.post(
            origin + "/api/v1/auth/login",
            data={"email": "circle-1@test.com", "password": "Circle2026!"},
        ).ok

        def tab(path):
            page = ctx.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(15000)
            page.goto(origin + path, wait_until="domcontentloaded")
            if path == "/error-types":
                expect(page.locator(".add-row button")).to_be_enabled(timeout=15000)
            else:
                page.locator(".fab-add").wait_for()
            return page

        def add(page, name):
            page.locator(".add-row input").fill(name)
            page.locator(".add-row button").click()

        def verify(expected):
            for page in (left, right):
                expect(page.locator(".row-name")).to_have_text(expected)
            rows = client.get(base, headers=me).json()["data"]["custom"]
            assert [row["name"] for row in rows] == expected

        try:
            left, right, book = tab("/error-types"), tab("/error-types"), tab("/mistakes")
            held = []
            pending_name = None

            def delay(route):
                nonlocal pending_name
                request = route.request
                if pending_name is None or request.method != "POST":
                    return route.fallback()
                assert request.post_data_json == {"name": pending_name}
                pending_name = None
                # The server commits the first addition but this tab receives it last.
                response = route.fetch(max_redirects=0)
                assert response.ok
                held.append((route, response))

            # Register once. A background GET must not consume a one-shot route.
            left.route(origin + base, delay)

            def hold_add(name):
                nonlocal pending_name
                pending_name = name
                add(left, name)
                expect(left.locator(".add-row button")).to_be_disabled()
                deadline = time.monotonic() + 10
                while not held and time.monotonic() < deadline:
                    left.wait_for_timeout(50)
                assert len(held) == 1
                return held.pop()

            route, response = hold_add("漏写条件")
            add(right, "遗漏单位")
            expect(right.locator(".row-name")).to_have_text(["遗漏单位"])
            route.fulfill(response=response)
            verify(["漏写条件", "遗漏单位"])

            # A fresh tab reads the committed row and deletes it before its creator gets the ACK.
            route, response = hold_add("临时错因")
            observer = tab("/error-types")
            verify(["漏写条件", "遗漏单位", "临时错因"])
            observer.get_by_label("删除临时错因").click()
            observer.get_by_test_id("confirm-ok").click()
            verify(["漏写条件", "遗漏单位"])
            observer.close()
            route.fulfill(response=response)
            expect(left.locator(".add-row button")).to_be_enabled(timeout=15000)
            verify(["漏写条件", "遗漏单位"])
            ctx.set_offline(True)
            expect(left.locator(".add-row button")).to_be_disabled()
            book.locator(".fab-add").click()
            book.get_by_text("漏写条件", exact=True).click()
            expect(book.get_by_text("遗漏单位", exact=True)).to_be_visible()
            expect(book.get_by_text("临时错因", exact=True)).to_have_count(0)
            book.locator('textarea[placeholder^="题目"]').fill("保留原标签")
            book.locator(".mk-save-bar button").click()
            expect(book.locator(".mk-reason")).to_have_text("漏写条件")
            ctx.set_offline(False)
            for page in (left, right):
                expect(page.locator(".add-row button")).to_be_enabled()
            left.get_by_label("重命名漏写条件").click()
            left.locator(".inline-input").fill("边界条件")
            left.locator(".mini.ok").click()
            add(right, "正负号")
            verify(["边界条件", "遗漏单位", "正负号"])
            left.get_by_label("删除边界条件").click()
            left.get_by_test_id("confirm-ok").click()
            add(right, "计算顺序")
            expected = ["遗漏单位", "正负号", "计算顺序"]
            verify(expected)
            ctx.set_offline(True)
            book.locator(".fab-add").click()
            for name in expected:
                expect(book.get_by_text(name, exact=True)).to_be_visible()
            for name in ("边界条件", "漏写条件"):
                expect(book.get_by_text(name, exact=True)).to_have_count(0)
            ctx.set_offline(False)
            for page in (left, right):
                expect(page.locator(".add-row button")).to_be_enabled()
            verify(expected)
            book.goto(origin + "/mistakes", wait_until="domcontentloaded")
            expect(book.locator(".mk-reason")).to_have_text("漏写条件", timeout=15000)
            assert not errors
        finally:
            browser.close()


def test_separate_clients_do_not_lose_renamed_reason(client):
    from contextlib import closing

    from playwright.sync_api import expect, sync_playwright

    _, me = account(client, admin(client), 1)
    assert client.put("/api/v1/users/me", headers=me, json={"onboarding_state": "done"}).is_success
    base = "/api/v1/mistake/error-types"
    original = client.post(base, headers=me, json={"name": "原错因"}).json()["data"]

    @client.app.get("/error-types")
    def index():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist" / "index.html")

    with (
        local_site(client.app) as origin,
        sync_playwright() as pw,
        closing(pw.chromium.launch(executable_path=os.getenv("MISTAKE_CHROMIUM"))) as browser,
    ):

        def device():
            ctx = browser.new_context(locale="zh-CN", service_workers="block")
            ctx.route(
                "**/*",
                lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort(),
            )
            assert ctx.request.post(
                origin + "/api/v1/auth/login",
                data={"email": "circle-1@test.com", "password": "Circle2026!"},
            ).ok
            page = ctx.new_page()
            page.goto(origin + "/error-types", wait_until="domcontentloaded")
            expect(page.get_by_label("删除原错因")).to_be_enabled(timeout=20000)
            return page

        left, right = device(), device()
        right.get_by_label("删除原错因").click()
        left.get_by_label("重命名原错因").click()
        left.locator(".inline-input").fill("保留新名称")
        left.locator(".mini.ok").click()
        expect(left.locator(".row-name")).to_have_text("保留新名称")
        with right.expect_response(
            lambda res: res.request.method == "DELETE" and res.url.startswith(origin + base + "/")
        ) as response:
            right.get_by_test_id("confirm-ok").click()
        rows = client.get(base, headers=me).json()["data"]["custom"]
        assert [r["name"] for r in rows] == ["保留新名称"]
        assert rows[0]["id"] == original["id"]
        assert response.value.status == 409
        expect(right.locator(".row-name")).to_have_text("保留新名称")
        # The confirmation must stay stale even if the name returns to its old text.
        right.get_by_label("删除保留新名称").click()
        for before, after in [("保留新名称", "再次改名"), ("再次改名", "保留新名称")]:
            left.get_by_label("重命名" + before).click()
            left.locator(".inline-input").fill(after)
            left.locator(".mini.ok").click()
            expect(left.locator(".row-name")).to_have_text(after)
        with right.expect_response(
            lambda res: res.request.method == "DELETE" and res.url.startswith(origin + base + "/")
        ) as stale:
            right.get_by_test_id("confirm-ok").click()
        assert stale.value.status == 409
        updated = client.get(base, headers=me).json()["data"]["custom"]
        assert len(updated) == 1 and updated[0]["id"] == original["id"]
        assert updated[0]["version"] != rows[0]["version"]
        expect(right.locator(".add-row button")).to_be_enabled()
        right.context.set_offline(True)
        expect(right.locator(".add-row button")).to_be_disabled()
        expect(right.locator(".row-name")).to_have_text("保留新名称")
