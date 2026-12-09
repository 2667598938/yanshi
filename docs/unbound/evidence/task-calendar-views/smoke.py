"""Exercise the planning calendar on real Chromium with an isolated sync API."""

import json
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-task-calendar-views"))
OUTPUT.mkdir(parents=True, exist_ok=True)
BASE = f"{ORIGIN}/api/v1"
JANUARY = "2028-01-31"
FEBRUARY = "2028-02-29"
MARCH = "2028-03-01"
DEADLINE = "2028-03-10"
WIDTHS = [1920, 1440, 1280, 1024, 768, 390, 360]


def data(response):
    assert response.ok, (response.url.split("?")[0], response.status)
    return response.json()["data"]


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    api = p.request.new_context()
    admin = data(api.post(f"{BASE}/auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    credentials = {"email": f"calendar-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(api.post(f"{BASE}/admin/members",
                  headers={"Authorization": f"Bearer {admin['access_token']}"},
                  data={**credentials, "nickname": "日历验收"}))
    account = data(context.request.post(f"{BASE}/auth/login", data=credentials))
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    task_id = f"task_{uuid4().hex}"
    title = "核对闰月考研计划"
    record = {"id": task_id, "type": "task", "title": title, "scheduledDay": FEBRUARY,
              "originalScheduledDay": FEBRUARY, "dueDate": DEADLINE,
              "subjectId": "other", "done": 0, "createdAt": int(datetime.now().timestamp() * 1000)}
    data(api.post(f"{BASE}/sync/commands", headers=headers, data={"operationId": uuid4().hex,
                  "changes": [{"id": task_id, "expectedRevision": 0, "record": record}]}))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{ORIGIN}/tasks?schedule={JANUARY}")
    expect(page.get_by_role("heading", name="周排期")).to_be_visible()
    page.get_by_role("button", name="月视图").click()
    month = page.locator(".month-days")
    expect(month).to_have_attribute("aria-label", "2028年1月排期")

    def date_button(day):
        return month.locator(f'[data-date="{day}"]')

    def task_in(day):
        return page.locator(f'.week-column[data-day="{day}"] li').filter(has_text=title)

    def expect_cloud_date(day):
        for _ in range(65):
            records = data(api.get(f"{BASE}/sync/records", headers=headers))["records"]
            row = next(row for row in records if row["id"] == task_id)
            if row["record"]["scheduledDay"] == day:
                assert row["record"]["originalScheduledDay"] == FEBRUARY
                assert row["record"]["dueDate"] == DEADLINE
                return
            page.wait_for_timeout(200)
        raise AssertionError(f"Cloud did not receive expected date {day}")

    expect(date_button(JANUARY)).to_have_attribute("aria-pressed", "true")
    assert month.locator("button").first.get_attribute("data-date") == "2027-12-27"
    assert month.locator("button").last.get_attribute("data-date") == "2028-02-06"
    assert month.locator("button").count() == 42
    page.evaluate("""() => {
      window.monthFrames = [];
      document.addEventListener('animationstart', event => {
        if (!event.animationName.startsWith('calendar-arrival')) return;
        const grid = event.target;
        const track = () => {
          if (!grid.isConnected || grid.getAnimations().length === 0) return;
          window.monthFrames.push(getComputedStyle(grid).transform);
          requestAnimationFrame(track);
        };
        requestAnimationFrame(track);
      });
    }""")
    page.get_by_role("button", name="下月").click()
    expect(date_button(FEBRUARY)).to_have_attribute("aria-pressed", "true")
    expect(date_button(FEBRUARY)).to_contain_text("1 项")
    expect(task_in(FEBRUARY)).to_be_visible()
    page.wait_for_function("new Set(window.monthFrames).size >= 3")
    frames = len(set(page.evaluate("window.monthFrames")))
    page.screenshot(path=OUTPUT / "desktop-leap-month.png", full_page=True)

    task_in(FEBRUARY).locator(".task-grip").drag_to(date_button(MARCH))
    expect(month).to_have_attribute("aria-label", "2028年3月排期")
    expect(date_button(MARCH)).to_contain_text("1 项")
    expect(task_in(MARCH)).to_be_visible()
    expect_cloud_date(MARCH)
    page.get_by_role("button", name="撤销", exact=True).click()
    expect(task_in(FEBRUARY)).to_be_visible()
    expect_cloud_date(FEBRUARY)

    date_button(FEBRUARY).focus()
    page.keyboard.press("ArrowRight")
    expect(date_button(MARCH)).to_be_focused()
    expect(date_button(MARCH)).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("ArrowLeft")
    expect(date_button(FEBRUARY)).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(date_button("2028-03-07")).to_be_focused()
    page.keyboard.press("ArrowUp")
    expect(date_button(FEBRUARY)).to_be_focused()

    page.get_by_role("button", name="日视图").click()
    expect(page.get_by_role("heading", name="日排期")).to_be_visible()
    expect(task_in(FEBRUARY)).to_be_visible()
    page.get_by_role("button", name="后一天").click()
    expect(task_in(FEBRUARY)).to_have_count(0)
    page.get_by_role("button", name="前一天").click()
    expect(task_in(FEBRUARY)).to_be_visible()
    page.get_by_role("button", name="周视图").click()
    expect(page.locator(f'.week-days [data-date="{FEBRUARY}"]')).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="月视图").click()
    task_title = task_in(FEBRUARY).get_by_role("button", name=title, exact=True)
    task_title.press("Enter")
    editor = page.get_by_role("dialog", name="编辑任务")
    expect(editor.get_by_placeholder("如：高数极限章节习题做完")).to_be_focused()
    expect(editor.get_by_label("截止日期")).to_have_value(DEADLINE)
    page.keyboard.press("Escape")
    expect(editor).not_to_be_visible()
    expect(task_title).to_be_focused()
    expect(date_button(FEBRUARY)).to_have_attribute("aria-pressed", "true")
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth") == width, width
        assert month.locator("button").count() == 35
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    expect(date_button(FEBRUARY)).to_have_attribute("aria-pressed", "true")
    assert month.evaluate("element => getComputedStyle(element).animationName") == "none"
    page.screenshot(path=OUTPUT / "mobile-month-dark.png", full_page=True)
    page.get_by_role("button", name="日视图").click()
    expect(task_in(FEBRUARY)).to_be_visible()
    page.screenshot(path=OUTPUT / "mobile-day-dark.png", full_page=True)

    for boundary, missing_period in [("0001-01-01", "上月"), ("9999-12-31", "下月")]:
        page.goto(f"{ORIGIN}/tasks?schedule={boundary}")
        page.get_by_role("button", name="月视图").click()
        expect(page.get_by_role("button", name=missing_period, exact=True)).to_be_disabled()
        expect(date_button(boundary)).to_have_attribute("aria-pressed", "true")
    assert not errors, errors
    report = {"browser": browser.version, "viewportWidths": WIDTHS, "mondayFirst": True,
              "leapDayClamp": True, "crossMonthDragAndUndoSynced": True,
              "keyboardFocusAcrossMonths": True, "datePersistsAcrossViews": True,
              "distinctCalendarTransforms": frames, "darkAndReducedMotion": True,
              "editorRetainsCalendarSelectionAndFocus": True,
              "dateBounds": True, "pageErrors": errors}
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
