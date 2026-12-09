"""Verify that creating a task from a date produces one synchronized task."""

import json
import os
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-calendar-task-creation"))
OUTPUT.mkdir(parents=True, exist_ok=True)
BASE = f"{ORIGIN}/api/v1"
SELECTED = "2028-02-29"
DEADLINE = "2028-02-28"
JUMP = "2028-02-27"
TITLE_FIELD = "如：高数极限章节习题做完"


def data(response):
    assert response.ok, (response.url.split("?")[0], response.status)
    return response.json()["data"]


def add_from_selected(page):
    trigger = page.locator(".week-column.selected").get_by_role("button", name="新建任务", exact=False)
    trigger.press("Enter")
    editor = page.get_by_role("dialog", name="新建任务")
    expect(editor.get_by_placeholder(TITLE_FIELD)).to_be_focused()
    expect(editor.locator(".task-schedule-summary")).to_contain_text("2月29日")
    expect(editor.get_by_label("截止日期")).to_have_value("")
    return trigger, editor


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    api = p.request.new_context()
    admin = data(api.post(f"{BASE}/auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    credentials = {"email": f"date-task-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(api.post(f"{BASE}/admin/members",
                  headers={"Authorization": f"Bearer {admin['access_token']}"},
                  data={**credentials, "nickname": "日历新建验收"}))
    account = data(context.request.post(f"{BASE}/auth/login", data=credentials))
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def matching(title):
        response = api.get(f"{BASE}/sync/records", headers=headers)
        return [row for row in data(response)["records"] if row["record"].get("title") == title]

    def wait_for_created(title, due):
        for _ in range(65):
            rows = matching(title)
            if rows:
                assert len(rows) == 1
                assert rows[0]["revision"] == 1
                task = rows[0]["record"]
                assert task["scheduledDay"] == SELECTED
                assert task["originalScheduledDay"] == SELECTED
                assert task["dueDate"] == due
                return
            page.wait_for_timeout(200)
        raise AssertionError("Created task did not reach sync API")

    page.goto(f"{ORIGIN}/tasks?schedule={JUMP}")
    page.get_by_role("button", name="月视图").click()
    calendar_date = page.locator(f'.month-days [data-date="{SELECTED}"]')
    calendar_date.click()
    expect(calendar_date).to_have_attribute("aria-pressed", "true")
    trigger, editor = add_from_selected(page)
    editor.get_by_placeholder(TITLE_FIELD).fill("这条取消草稿不应同步")
    page.keyboard.press("Escape")
    expect(editor).not_to_be_visible()
    expect(trigger).to_be_focused()
    assert matching("这条取消草稿不应同步") == []
    page.evaluate("""() => {
      window.newTaskFrames = [];
      document.addEventListener('animationstart', event => {
        if (!event.animationName.startsWith('schedule-arrival')) return;
        const row = event.target;
        const track = () => {
          if (!row.isConnected || !row.getAnimations().length) return;
          window.newTaskFrames.push(getComputedStyle(row).transform);
          requestAnimationFrame(track);
        };
        requestAnimationFrame(track);
      });
    }""")
    title = "从月历新建模拟题"
    trigger, editor = add_from_selected(page)
    editor.get_by_placeholder(TITLE_FIELD).fill(title)
    editor.get_by_role("button", name="预计用时加 15 分钟").press("Enter")
    editor.get_by_role("button", name="保存", exact=True).press("Enter")
    expect(editor).not_to_be_visible()
    expect(trigger).to_be_focused()
    expect(calendar_date).to_contain_text("1 项")
    expect(calendar_date).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".week-column.selected").get_by_text(title, exact=True)).to_be_visible()
    page.wait_for_function("new Set(window.newTaskFrames).size >= 3")
    frames = len(set(page.evaluate("window.newTaskFrames")))
    wait_for_created(title, "")
    page.screenshot(path=OUTPUT / "desktop-calendar-created.png", full_page=True)

    page.set_viewport_size({"width": 360, "height": 800})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    page.get_by_role("button", name="日视图").click()
    late_title = "确认后继续排到闰日"
    context.set_offline(True)
    trigger, editor = add_from_selected(page)
    editor.get_by_placeholder(TITLE_FIELD).fill(late_title)
    deadline = editor.get_by_label("截止日期")
    deadline.fill(DEADLINE)
    warning = editor.get_by_role("checkbox", name="排期晚于截止日，仍按所选日期排期")
    submit = editor.get_by_role("button", name="保存", exact=True)
    expect(submit).to_be_disabled()
    warning.check()
    expect(submit).to_be_enabled()
    deadline.fill("2028-02-27")
    expect(submit).to_be_disabled()
    deadline.fill(DEADLINE)
    warning.check()
    assert editor.locator(".sheet").evaluate("sheet => getComputedStyle(sheet).backgroundColor") == "rgb(20, 31, 52)"
    page.screenshot(path=OUTPUT / "mobile-late-date-confirmation.png", full_page=True)
    submit.click()
    expect(editor).not_to_be_visible()
    expect(page.locator(".week-column.selected").get_by_text(late_title, exact=True)).to_be_visible()
    expect(page.get_by_role("region", name="当日计划负荷")).to_contain_text("已估用时 15 分钟")
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    assert matching(late_title) == []
    context.set_offline(False)
    wait_for_created(late_title, DEADLINE)
    page.goto(f"{ORIGIN}/tasks?schedule={SELECTED}")
    expect(page.locator(".week-column.selected").get_by_text(late_title, exact=True)).to_be_visible()

    guest = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    guest_page = guest.new_page()
    guest_page.on("pageerror", lambda error: errors.append(str(error)))
    guest_page.goto(f"{ORIGIN}/guest/tasks?schedule={SELECTED}")
    guest_page.get_by_role("button", name="日视图").click()
    guest_title = "游客从日历新建"
    _, editor = add_from_selected(guest_page)
    editor.get_by_placeholder(TITLE_FIELD).fill(guest_title)
    editor.get_by_role("button", name="保存", exact=True).click()
    expect(editor).not_to_be_visible()
    guest_page.reload()
    expect(guest_page.locator(".week-column.selected").get_by_text(guest_title, exact=True)).to_be_visible()
    assert matching(guest_title) == []

    assert not errors, errors
    report = {"browser": browser.version, "desktopWidth": 1440, "mobileWidth": 360,
              "calendarSelectionAndFocusRetained": True, "cancelProducesNoRecord": True,
              "oneSyncedRecordPerCreation": True, "originalDayAndSelectedDaySavedTogether": True,
              "deadlineOptionalAndIndependent": True, "lateDeadlineConfirmationResets": True,
              "offlineCreationSyncedOnReconnect": True, "distinctInsertionTransforms": frames,
              "darkCalendarEditor": True, "guestLocalSurvivesReload": True, "pageErrors": errors}
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
