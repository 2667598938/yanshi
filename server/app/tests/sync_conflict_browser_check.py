"""Opt-in two-tab check against the built web client and local test server."""

import os
from pathlib import Path

from starlette.responses import FileResponse

from app.tests.postgres_room_browser_check import local_site
from app.tests.test_room_sharing import account, admin
from app.tests.test_sync import op_id, send, task


def test_resolving_elsewhere_allows_next_task_edit(client):
    from playwright.sync_api import expect, sync_playwright

    _, me = account(client, admin(client), 1)
    assert client.put("/api/v1/users/me", headers=me, json={"onboarding_state": "done"}).is_success
    key = "task-shared-conflict"

    def update(revision, title):
        change = {"id": key, "expectedRevision": revision, "record": task(key, title)}
        assert send(client, me, op_id(), [change]).is_success

    @client.app.get("/tasks")
    def tasks():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

    update(0, "复习极限")
    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("MISTAKE_CHROMIUM"))
        try:
            ctx = browser.new_context(locale="zh-CN", service_workers="block")
            ctx.route(
                "**/*",
                lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort(),
            )
            assert ctx.request.post(
                origin + "/api/v1/auth/login",
                data={"email": "circle-1@test.com", "password": "Circle2026!"},
            ).ok

            def open_tasks():
                page = ctx.new_page()
                page.goto(origin + "/tasks", wait_until="domcontentloaded")
                return page

            first = open_tasks()
            checkbox = first.get_by_role("button", name="完成任务：复习极限", exact=True)
            expect(checkbox).to_be_visible(timeout=15000)
            ctx.set_offline(True)
            checkbox.click()
            expect(first.get_by_role("button", name="重开任务：复习极限")).to_be_visible()
            update(1, "复习函数极限")
            ctx.set_offline(False)
            expect(first.locator(".cf-card")).to_contain_text("复习函数极限", timeout=15000)
            second = open_tasks()
            expect(second.locator(".cf-card")).to_contain_text("复习函数极限", timeout=15000)
            second.locator(".cf-btn.cloud").click()
            expect(second.locator(".cf-card")).to_have_count(0)
            expect(second.get_by_role("button", name="完成任务：复习函数极限")).to_be_visible()
            second.close()

            # Only the original window can consume this new version.
            update(2, "复习函数极限并整理错题")
            first.bring_to_front()
            with first.expect_request("**/api/v1/sync/records*"):
                first.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            expect(first.locator(".cf-card")).to_have_count(0, timeout=10000)
            expect(
                first.get_by_role("button", name="完成任务：复习函数极限并整理错题")
            ).to_be_visible(timeout=10000)
            snapshot = client.get("/api/v1/sync/records", headers=me).json()["data"]
            saved = next(row for row in snapshot["records"] if row["id"] == key)
            assert saved["revision"] == 3 and saved["record"]["done"] == 0
        finally:
            browser.close()
