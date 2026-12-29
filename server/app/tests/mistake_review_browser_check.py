"""T18: real browser storage and synchronization, with accelerated offline review intervals."""

import json
import os
import time
from pathlib import Path

from sqlalchemy import select
from starlette.responses import FileResponse

from app.models import LearningRecord
from app.tests.postgres_room_browser_check import local_site
from app.tests.test_room_sharing import account, admin


def test_eight_reviews_with_offline_retry(client):
    from playwright.sync_api import expect, sync_playwright

    uid, me = account(client, admin(client), 1)
    assert client.put("/api/v1/users/me", headers=me, json={"onboarding_state": "done"}).is_success

    @client.app.get("/mistakes")
    def mistakes():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

    def cloud():
        with client.app.state.session_factory() as db:
            data = db.scalars(
                select(LearningRecord.body).where(
                    LearningRecord.user_id == uid, LearningRecord.deleted == 0
                )
            ).all()
        return [row for row in map(json.loads, data) if row["type"] == "mistake"]

    errors = []
    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("MISTAKE_CHROMIUM"))

        def open_book(width):
            ctx = browser.new_context(
                viewport={"width": width, "height": 844}, locale="zh-CN", service_workers="block"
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
            page.clock.install()
            page.goto(origin + "/mistakes", wait_until="domcontentloaded")
            page.locator(".fab-add").wait_for()
            page.wait_for_function("localStorage.getItem('yanshi:clock-offset') !== null")
            return page

        try:
            page = open_book(390)
            page.locator(".fab-add").click()
            page.locator(".mk-main-card").wait_for()
            page.context.set_offline(True)
            # Start in a known local morning, without changing the machine clock.
            page.clock.fast_forward(
                page.evaluate(
                    """() => {
                        const date = new Date()
                        date.setDate(date.getDate() + 1)
                        return date.setHours(9, 0, 0, 0) - Date.now()
                    }"""
                )
            )
            page.get_by_role("button", name="计算失误", exact=True).click()
            page.locator('textarea[placeholder^="题目"]').fill("复习节点测试")
            page.locator(".mk-save-bar button").click()
            expect(page.locator(".due-cap")).to_contain_text("今天稍后 1 道")
            status = page.get_by_label("复习状态", exact=True)
            status.select_option("due")
            expect(page.locator(".mk-card")).to_have_count(0)
            status.select_option("later")
            page.get_by_label("错误原因", exact=True).select_option("calc")
            expect(page.locator(".mk-card")).to_have_count(1)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.locator(".mk-card").click()
            yes = page.locator(".review-actions .btn-primary")
            no = page.locator(".review-actions .btn-ghost")
            count = page.locator(".due-num")
            # Fail at stage zero, then go forward and back once before completing all stages.
            rounds = [0, 0, 1, 0, 1, 2, 3, 4, 5, 6, 7]
            minutes = [5, 30, 720, 1440, 2880, 5760, 10080, 21600]
            for index, stage in enumerate(rounds):
                expect(page.locator(".stage-text")).to_have_text(f"第 {stage + 1} / 8 轮复习")
                expect(yes).to_be_disabled()
                expect(no).to_be_disabled()
                expect(count).to_have_text("0 道待复习")
                page.clock.fast_forward(minutes[stage] * 60000 + 1000)
                expect(count).to_have_text("1 道待复习")
                if index == 0:
                    # A card opened early is still usable when it leaves the later filter.
                    expect(page.locator(".mk-card")).to_have_count(0)
                expect(yes).to_be_enabled()
                (no if index in (0, 2) else yes).click()
                expect(count).to_have_text("0 道待复习")
            expect(page.locator(".master-badge")).to_have_text("复习周期已完成")
            expect(page.locator(".review-actions")).to_have_count(0)
            assert not cloud()
            page.context.set_offline(False)
            deadline = time.monotonic() + 20
            # The first acknowledged version may be the replayed pre-review record.
            rows = cloud()
            while (
                not rows or len(rows[0]["history"]) < len(rounds)
            ) and time.monotonic() < deadline:
                page.wait_for_timeout(100)
                rows = cloud()
            assert len(rows) == 1
            record = rows[0]
            assert (
                record["stage"] == 8 and record["mastered"] == 1 and record["nextReviewAt"] is None
            )
            assert [h["fromStage"] for h in record["history"]] == rounds
            assert [h["intervalMinutes"] for h in record["history"]] == [minutes[n] for n in rounds]
            assert [h["remembered"] for h in record["history"]] == [
                i not in (0, 2) for i in range(len(rounds))
            ]
            desktop = open_book(1280)
            expect(desktop.locator(".mk-ok")).to_have_text("复习周期已完成", timeout=15000)
            expect(desktop.locator(".due-num")).to_have_text("0 道待复习")
            assert errors == []
        finally:
            browser.close()
