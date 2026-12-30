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
            # Start at 09:00 Beijing time regardless of the browser's timezone.
            page.clock.fast_forward(
                page.evaluate(
                    """() => {
                        const date = new Date()
                        date.setUTCDate(date.getUTCDate() + 1)
                        return date.setUTCHours(1, 0, 0, 0) - Date.now()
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


def test_review_study_day_across_devices_and_offline_restart(client, monkeypatch):
    """REV-T36/T37: two devices, one account and one server clock across Beijing midnight."""
    from datetime import UTC, datetime

    from playwright.sync_api import expect, sync_playwright

    from app.tests.test_sync import op_id, send

    _, me = account(client, admin(client), 1)
    assert client.put("/api/v1/users/me", headers=me, json={"onboarding_state": "done"}).is_success
    now = datetime(2026, 12, 29, 14, tzinfo=UTC)
    monkeypatch.setattr("app.services.sync.utcnow", lambda: now.replace(tzinfo=None))
    changes = []
    for hour in (14, 15, 16, 17):
        key = f"mk_hour_{hour}"
        record = {
            "id": key,
            "type": "mistake",
            "stage": 0,
            "mastered": 0,
            "content": f"{hour} UTC",
            "subjectId": "other",
            "createdAt": int(now.replace(hour=12).timestamp() * 1000),
            "nextReviewAt": int(now.replace(hour=hour).timestamp() * 1000),
        }
        changes.append({"id": key, "expectedRevision": 0, "record": record})
    assert send(client, me, op_id(), changes).is_success

    @client.app.get("/mistakes")
    def mistakes():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("MISTAKE_CHROMIUM"))

        def set_zone(page, zone):
            # Use the same CDP session for a live zone change on an open page.
            session = page.context.new_cdp_session(page)
            session.send("Emulation.setTimezoneOverride", {"timezoneId": zone})
            return session

        def device(zone, width, *, workers="block"):
            ctx = browser.new_context(
                viewport={"width": width, "height": 844}, locale="zh-CN", service_workers=workers
            )
            ctx.route(
                "**/*",
                lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort(),
            )
            assert ctx.request.post(
                origin + "/api/v1/auth/login",
                data={"email": "circle-1@test.com", "password": "Circle2026!"},
            ).ok
            ctx.clock.install(time=now)
            page = ctx.new_page()
            set_zone(page, zone)
            page.goto(origin + "/mistakes", wait_until="domcontentloaded")
            assert page.evaluate("Intl.DateTimeFormat().resolvedOptions().timeZone") == zone
            expect(page.locator(".mk-card")).to_have_count(4, timeout=15000)
            page.wait_for_function("localStorage.getItem('yanshi:clock-offset') !== null")
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            return page

        def check_evening(page):
            expect(page.locator(".due-num")).to_have_text("1 道待复习")
            expect(page.locator(".due-cap")).to_contain_text("今天稍后 1 道，下一次 23:00")
            future = page.locator(".mk-card").filter(has_text="17 UTC")
            expect(future.locator(".mk-next")).to_have_text("12-30 01:00")
            future.click()
            expect(page.locator(".stage-next")).to_contain_text("12-30 01:00")
            page.get_by_role("button", name="关闭错题详情").click()
            status = page.get_by_label("复习状态", exact=True)
            status.select_option("later")
            expect(page.locator(".mk-content")).to_have_text(["15 UTC"])
            status.select_option("all")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        try:
            east = device("Asia/Shanghai", 390)
            west = device("America/New_York", 1280, workers="allow")
            assert east.locator(".due-cap").inner_text() == west.locator(".due-cap").inner_text()
            check_evening(east)
            check_evening(west)
            west.wait_for_function("!!navigator.serviceWorker.controller")
            context = west.context
            context.set_offline(True)
            # Also reject all requests at the network boundary, including worker fetches.
            context.route("**/*", lambda r: r.abort("internetdisconnected"))
            west.close()
            reopened = context.new_page()
            response = reopened.goto(origin + "/mistakes", wait_until="domcontentloaded")
            assert response.from_service_worker
            cdp = set_zone(reopened, "America/New_York")
            reopened.wait_for_function("!!navigator.serviceWorker.controller")
            assert not reopened.evaluate("navigator.onLine")
            check_evening(reopened)
            assert reopened.evaluate("new Date().getTimezoneOffset()") == 300
            cdp.send("Emulation.setTimezoneOverride", {"timezoneId": "Pacific/Auckland"})
            assert reopened.evaluate("new Date().getTimezoneOffset()") == -780
            reopened.evaluate("window.dispatchEvent(new Event('focus'))")
            check_evening(reopened)
            east.context.set_offline(True)
            for page in (east, reopened):
                page.clock.fast_forward(2 * 3600000 + 1000)
                expect(page.locator(".due-num")).to_have_text("3 道待复习")
                expect(page.locator(".due-cap")).to_contain_text("今天稍后 1 道，下一次 01:00")
                page.get_by_label("复习状态", exact=True).select_option("later")
                expect(page.locator(".mk-content")).to_have_text(["17 UTC"])
        finally:
            browser.close()


def test_stale_tab_cannot_delete_new_review(client):
    """Two tabs share IndexedDB. An offline review must survive a stale delete and reconnect."""
    from playwright.sync_api import expect, sync_playwright

    from app.tests.test_sync import op_id, send

    uid, me = account(client, admin(client), 1)
    assert client.put("/api/v1/users/me", headers=me, json={"onboarding_state": "done"}).is_success
    key = "mk_stale_delete"
    record = {
        "id": key,
        "type": "mistake",
        "content": "离线复习不能被旧窗口删除",
        "subjectId": "other",
        "stage": 0,
        "mastered": 0,
        "createdAt": 1700000000000,
        "nextReviewAt": 1700000300000,
    }
    assert send(
        client, me, op_id(), [{"id": key, "expectedRevision": 0, "record": record}]
    ).is_success

    @client.app.get("/mistakes")
    def mistakes():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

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
            old, active = ctx.new_page(), ctx.new_page()
            for page in (old, active):
                page.goto(origin + "/mistakes", wait_until="domcontentloaded")
                page.locator(".mk-card").click(timeout=15000)
                expect(page.locator(".stage-text")).to_have_text("第 1 / 8 轮复习")
            ctx.set_offline(True)
            active.locator(".review-actions .btn-primary").click()
            expect(active.locator(".stage-text")).to_have_text("第 2 / 8 轮复习")
            old.locator(".mistake-detail-mask .ra-btn.danger").click()
            expect(old.locator(".stage-text")).to_have_text("第 2 / 8 轮复习")
            expect(old.locator(".review-actions .btn-primary")).to_be_disabled()

            # Hold both tabs' first online submissions, then deliver the responses
            # in reverse order. The backend must only commit one review.
            held = []

            def intercept(route):
                body = route.request.post_data_json
                if any(change["id"] == key for change in body["changes"]):
                    held.append((route, body))
                else:
                    route.continue_()

            ctx.route(origin + "/api/v1/sync/commands", intercept)
            ctx.set_offline(False)
            deadline = time.monotonic() + 20
            while len(held) < 2 and time.monotonic() < deadline:
                active.wait_for_timeout(50)
            assert len(held) == 2
            assert held[0][0].request.frame.page != held[1][0].request.frame.page
            assert held[0][1] == held[1][1]
            responses = [route.fetch() for route, _ in held]
            assert all(response.ok for response in responses)
            assert responses[0].json()["data"] == responses[1].json()["data"]
            for (route, _), response in reversed(list(zip(held, responses, strict=True))):
                # Pull starts only after this tab has handled the command receipt.
                with route.request.frame.page.expect_request("**/api/v1/sync/records*"):
                    route.fulfill(response=response)
            ctx.unroute(origin + "/api/v1/sync/commands", intercept)
            with client.app.state.session_factory() as db:
                row = db.get(LearningRecord, (uid, key))
                assert row is not None and not row.deleted
                assert row.revision == 2
                saved = json.loads(row.body)
            assert saved["content"] == record["content"]
            assert saved["stage"] == 1 and len(saved["history"]) == 1
            assert saved["history"][0]["remembered"] is True
        finally:
            browser.close()
