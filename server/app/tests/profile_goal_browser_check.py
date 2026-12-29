"""Opt-in #196 browser regression against the built app and a disposable database.

Build web/dist and run from the repository root:
bash server/scripts/check_postgres_room_migration.sh --browser -k test_goal_school_and_exam_survive_account_switch
"""

import io
import json
import os
import time
from contextlib import closing, redirect_stdout
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright
from starlette.responses import FileResponse

from app.models import User
from app.tests.postgres_room_browser_check import local_site
from app.tests.test_group_v1 import push
from app.tests.test_onboarding_register import _register
from app.tests.test_sync import op_id, task

DIST = Path(__file__).resolve().parents[3] / "web" / "dist"


def wait_for_profile(page, app, uid, **values):
    deadline = time.monotonic() + 15
    while True:
        with app.state.session_factory() as db:
            user = db.get(User, uid)
            found = {k: getattr(user, k) for k in values}
        if found == values:
            return
        if time.monotonic() > deadline:
            assert found == values
        # Pump Playwright events while the local outbox is syncing.
        page.wait_for_timeout(150)


def check_legacy_profile(page, app, uid, client, headers):
    # Simulate a restart with a persisted, previously rejected command.
    operation = op_id()
    page.evaluate(
        """async ({name, task, operationId}) => {
          const db = await new Promise((resolve, reject) => {
            const request = indexedDB.open(name)
            request.onsuccess = () => resolve(request.result)
            request.onerror = () => reject(request.error)
          })
          try {
            const tx = db.transaction(['kv','tasks','outbox','syncMeta'], 'readwrite')
            await new Promise((resolve, reject) => {
              tx.oncomplete = resolve
              tx.onabort = () => reject(tx.error)
              const settings = tx.objectStore('kv').get('learning-settings')
              const request = tx.objectStore('kv').get('profile')
              request.onsuccess = () => {
                const profile = request.result
                profile.value.exam_date = '2026-02-30'
                profile.value.signature = '原有签名'
                tx.objectStore('kv').put(profile)
                const {_rev, ...record} = profile
                const {type, ...local} = task
                tx.objectStore('tasks').add(local)
                const preferences = {
                  key: 'learning-settings', id: 'learning-settings', syncType: 'preferences',
                  value: {bulletText: ' '.repeat(81) + '坚持练习', focusMin: 45},
                }
                const revision = settings.result?._rev || 0
                tx.objectStore('kv').put({...preferences, _rev: revision})
                const dated = {...local, id:'legacy-date', title:'旧版待修正任务',
                  dueDate:'2026-02-30', scheduledDay:'2026-13-01', originalScheduledDay:'bad'}
                tx.objectStore('tasks').add(dated)
                const items = [
                  {id: 101, type, recordId: task.id, expectedRevision: 0, record: task, createdAt: 1},
                  {id: 102, type: 'profile', recordId: 'profile', expectedRevision: _rev,
                    record: {...record, type:'profile'}, createdAt: 2},
                  {id: 103, type: 'preferences', recordId: 'learning-settings',
                    expectedRevision: revision, record: {...preferences, type:'preferences'}, createdAt: 3},
                  {id: 104, type, recordId: dated.id, expectedRevision: 0,
                    record: {...dated, type}, createdAt: 4},
                ]
                for (const item of items) tx.objectStore('outbox').add(item)
                tx.objectStore('syncMeta').put({
                  key: 'pendingLearningCommand', value: {operationId, items}
                })
              }
            })
          } finally { db.close() }
        }""",
        {
            "name": f"yanshi_db_u{uid}",
            "task": task("legacy-task", "仍可同步"),
            "operationId": operation,
        },
    )
    posted = []

    def observe(response):
        if response.url.endswith("/api/v1/sync/commands"):
            body = response.request.post_data_json
            posted.append(
                (body["operationId"], [c["id"] for c in body["changes"]], response.status)
            )

    page.on("response", observe)
    # Wait for the task-only retry to complete before testing a second restart.
    with page.expect_response(
        lambda r: r.url.endswith("/api/v1/sync/commands") and r.ok, timeout=15000
    ):
        page.reload()
    repair = page.get_by_role("form", name="修正个人资料")
    expect(repair).to_contain_text("2026-02-30", timeout=15000)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    with page.expect_request("**/api/v1/sync/records*"):
        page.reload()
    expect(repair).to_contain_text("2026-02-30", timeout=15000)
    preferences = page.get_by_role("region", name="修正学习偏好")
    expect(preferences).to_contain_text("坚持练习")
    dates = page.get_by_role("region", name="修正待同步日期")
    expect(dates).to_contain_text("旧版待修正任务")
    assert len(posted) == 4 and len({r[0] for r in posted}) == 4
    assert posted[0] == (
        operation,
        ["legacy-task", "profile", "learning-settings", "legacy-date"],
        400,
    )
    assert posted[1][1:] == (["legacy-task", "learning-settings", "legacy-date"], 400)
    assert posted[2][1:] == (["legacy-task", "legacy-date"], 400)
    assert posted[3][1:] == (["legacy-task"], 200)
    snapshot = client.get("/api/v1/sync/records", headers=headers).json()["data"]
    assert any(r["id"] == "legacy-task" and r["revision"] == 1 for r in snapshot["records"])
    wait_for_profile(page, app, uid, exam_date="2030-12-21")
    submit = repair.get_by_role("button", name="保存修正并同步")
    submit.click()
    expect(page.get_by_role("alert").filter(has_text="考试日期无效")).to_be_visible()
    repair.get_by_label("考试日期", exact=True).fill("2032-02-29")
    with page.expect_response("**/api/v1/sync/commands") as result:
        submit.click()
    assert result.value.ok
    expect(repair).not_to_be_visible()
    wait_for_profile(
        page, app, uid, exam_date="2032-02-29", signature="原有签名", daily_goal_min=120
    )
    expect(preferences).to_be_visible()
    with page.expect_response("**/api/v1/sync/commands") as result:
        preferences.get_by_role("button", name="确认修正学习偏好并同步").click()
    assert result.value.ok and posted[-1][1:] == (["learning-settings"], 200)
    expect(preferences).not_to_be_visible()
    snapshot = client.get("/api/v1/sync/records", headers=headers).json()["data"]
    record = next(r for r in snapshot["records"] if r["id"] == "learning-settings")
    assert record["record"]["value"]["bulletText"] == "坚持练习"
    assert record["record"]["value"]["focusMin"] == 45
    expect(dates).to_contain_text("2026-02-30")
    due = dates.get_by_label("截止日期", exact=True)
    due.fill("2032-02-29")
    clear_due = dates.get_by_role("checkbox", name="清除截止日期")
    clear_due.check()
    expect(due).to_be_disabled()
    clear_due.uncheck()
    expect(due).to_have_value("2032-02-29")
    dates.get_by_role("checkbox", name="清除排期日期").check()
    submit_dates = dates.get_by_role("button", name="确认修正日期并同步")
    submit_dates.click()
    expect(dates).to_contain_text("2026-13-01")
    expect(dates).to_contain_text("bad")
    assert not dates.locator("form").evaluate("form => form.checkValidity()")
    assert not any(ids == ["legacy-date"] for _, ids, _ in posted)
    dates.get_by_role("checkbox", name="清除本机原排期日期").check()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    with page.expect_response("**/api/v1/sync/commands") as result:
        submit_dates.click()
    assert result.value.ok and posted[-1][1:] == (["legacy-date"], 200)
    expect(dates).not_to_be_visible()
    snapshot = client.get("/api/v1/sync/records", headers=headers).json()["data"]
    record = next(r for r in snapshot["records"] if r["id"] == "legacy-date")
    assert record["record"]["dueDate"] == "2032-02-29"
    assert record["record"]["scheduledDay"] == record["record"]["originalScheduledDay"] == ""
    assert record["record"]["title"] == "旧版待修正任务"
    page.remove_listener("response", observe)


@pytest.mark.parametrize("width", [390, 1280])
def test_goal_school_and_exam_survive_account_switch(client, width):
    app = client.app

    def frontend():
        return FileResponse(DIST / "index.html")

    for route in (
        "/onboarding",
        "/login",
        "/me",
        "/me/account",
        "/me/data",
        "/me/content",
        "/me/learning",
    ):
        app.add_api_route(route, frontend, include_in_schema=False)
    with redirect_stdout(io.StringIO()):
        a, b = (_register(client, f"synthetic-{x}@test.com") for x in ("first", "second"))
    first, second = a["user"]["id"], b["user"]["id"]
    with app.state.session_factory.begin() as db:
        u = db.get(User, second)
        u.daily_goal_min = 0
        u.onboarding_state = "done"
        u.target_school = "own-school"
    headers = {"Authorization": "Bearer " + a["access_token"]}
    push(
        client,
        headers,
        [
            {
                "id": "node-check",
                "type": "timeNode",
                "value": {
                    "node_name": "自建模拟考试",
                    "target_date": "2030-12-21",
                    "show_on_home": True,
                    "custom_msg": "自建提醒",
                },
            }
        ],
    )
    errors = []
    with (
        local_site(app) as origin,
        sync_playwright() as pw,
        closing(pw.chromium.launch(executable_path=os.getenv("ROOM_CHROMIUM"))) as browser,
    ):
        context = browser.new_context(
            viewport={"width": width, "height": 844}, locale="zh-CN", service_workers="block"
        )
        context.route(
            "**/*", lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort()
        )

        def login(which):
            result = context.request.post(
                origin + "/api/v1/auth/login",
                data={"email": f"synthetic-{which}@test.com", "password": "Friend2028"},
            )
            assert result.ok
            return {"Authorization": "Bearer " + result.json()["data"]["access_token"]}

        login("first")
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(12000)

        def go(path):
            page.goto(origin + path, wait_until="domcontentloaded")

        def signout():
            go("/me/data")
            page.get_by_text("退出登录", exact=True).click()
            page.wait_for_url("**/login*")

        # A new user skips the date and school, then saves a non-hour goal.
        go("/")
        expect(page.locator("#ob-exam-date")).to_have_value("")
        page.get_by_text("暂不设置考试日期", exact=True).click()
        page.get_by_text("暂不选择梦校", exact=True).click()
        page.locator("#ob-daily-goal").fill("95")
        page.locator(".ob-next").click()
        page.locator(".ob-finish").click()
        expect(page.locator(".exam-strip")).to_contain_text("初试日期未设置")
        expect(page.locator(".time-node h3")).to_have_text(["自建模拟考试"])
        wait_for_profile(
            page, app, first, daily_goal_min=95, onboarding_state="done", exam_date=None
        )
        page.locator(".exam-edit-btn").click()
        page.locator(".exam-date-input").fill("2030-12-21")
        page.locator(".exam-save-btn").click()
        wait_for_profile(page, app, first, exam_date="2030-12-21")
        page.reload()
        expect(page.locator(".exam-date")).to_have_text("2030-12-21")
        page.locator(".home-more > summary").click()
        expect(page.locator(".goal-card")).to_contain_text("0 分钟 / 1 小时 35 分 (0%)")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        expect(page.locator(".time-node h3").filter(has_text="自建模拟考试")).to_be_visible()
        go("/me/account")
        expect(page.locator(".school-chip")).to_have_text("选择你的梦校")
        goal = page.locator(".today-goal small")
        expect(goal).to_be_visible()
        expected_goal = "0% · 目标 1 小时 35 分"
        expect(goal).to_have_text(expected_goal)
        expect(page.locator(".goal-head strong")).to_have_text("0m / 1h 35m")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        go("/me/learning")
        row = page.locator("button.row").filter(has_text="每日专注目标")
        minutes = page.get_by_label("自定义目标（分钟）")
        expect(row.locator(".row-val")).to_have_text("1 小时 35 分")
        row.click()
        expect(minutes).to_have_value("95")
        page.get_by_role("button", name="2 小时", exact=True).click()
        wait_for_profile(page, app, first, daily_goal_min=120)
        # A malformed backup must not enqueue a profile that blocks the next edit.
        go("/me/data")
        backup = {
            "app": "yanshi",
            "version": 5,
            "ownerId": first,
            "profile": {"daily_goal_min": True},
            "subjects": [],
            "tasks": [],
            "sessions": [],
            "mistakes": [],
            "timeNodes": [],
        }
        page.locator('input[accept*="json"]').set_input_files(
            {
                "name": "goal.json",
                "mimeType": "application/json",
                "buffer": json.dumps(backup).encode(),
            }
        )
        expect(page.get_by_text("备份中的每日专注目标无效，请检查分钟数")).to_be_visible()
        expect(page.get_by_text("合并恢复", exact=True)).not_to_be_visible()
        backup["profile"] = {"exam_date": "2026-02-30"}
        page.locator('input[accept*="json"]').set_input_files(
            {
                "name": "exam.json",
                "mimeType": "application/json",
                "buffer": json.dumps(backup).encode(),
            }
        )
        expect(page.get_by_text("备份中的考试日期无效，请使用正确的年-月-日")).to_be_visible()
        expect(page.get_by_text("合并恢复", exact=True)).not_to_be_visible()
        backup["profile"] = {"nickname": "合法昵称"}
        backup["tasks"] = [{**task("invalid-date"), "dueDate": "2026-02-30"}]
        page.locator('input[accept*="json"]').set_input_files(
            {
                "name": "tasks.json",
                "mimeType": "application/json",
                "buffer": json.dumps(backup).encode(),
            }
        )
        expect(page.get_by_text("备份中的截止日期无效，请检查年、月、日")).to_be_visible()
        expect(page.get_by_text("合并恢复", exact=True)).not_to_be_visible()
        # A task cannot reuse the ID of the time node synced at sign-in.
        backup["tasks"] = [task("node-check")]
        page.locator('input[accept*="json"]').set_input_files(
            {
                "name": "collision.json",
                "mimeType": "application/json",
                "buffer": json.dumps(backup).encode(),
            }
        )
        expect(
            page.get_by_text("备份中的记录标识与本机其他类型的记录冲突", exact=False)
        ).to_be_visible()
        expect(page.get_by_text("合并恢复", exact=True)).not_to_be_visible()
        check_legacy_profile(page, app, first, client, headers)
        go("/me/learning")
        row.click()
        expect(minutes).to_have_value("120")
        minutes.fill("1441")
        minutes.press("Enter")
        expect(page.locator("#goal-error")).to_be_visible()
        expect(row.locator(".row-val")).to_have_text("2 小时")
        minutes.fill("95")
        page.locator(".goal-custom button").click()
        expect(minutes).not_to_be_visible()
        wait_for_profile(page, app, first, daily_goal_min=95, exam_date="2032-02-29")
        page.reload()
        row.click()
        expect(minutes).to_have_value("95")
        assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        signout()
        # The second account has a rest day and an initially missing school.
        other = login("second")
        go("/me/account")
        expect(goal).to_have_text("休息日")
        expect(page.locator(".school-chip")).to_have_text("梦校资料暂不可用")
        go("/me/learning")
        row.click()
        expect(minutes).to_have_value("")
        expect(page.locator(".goal-opt.on")).to_have_count(0)
        go("/me/content")
        school = page.locator("button.row").filter(has_text="我的梦校").locator(".row-val")
        expect(school).to_have_text("梦校资料暂不可用")
        wait_for_profile(page, app, second, target_school="own-school", daily_goal_min=0)
        result = client.post(
            "/api/v1/schools",
            headers=other,
            json={"key": "own-school", "name": "自建示例大学", "short": "示例大学"},
        )
        assert result.is_success
        page.reload()
        expect(school).to_have_text("示例大学")
        go("/me/account")
        expect(page.locator(".school-chip")).to_have_text("自建示例大学")
        # Reuse this browser and its IndexedDB on the way back.
        signout()
        login("first")
        go("/me/account")
        expect(page.locator(".school-chip")).to_have_text("选择你的梦校")
        expect(goal).to_have_text(expected_goal)
        wait_for_profile(page, app, first, daily_goal_min=95, exam_date="2032-02-29")
        assert not errors, errors
