"""Exercise manual task scheduling against an isolated FastAPI and real Chromium."""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-task-week-planner"))
OUTPUT.mkdir(parents=True, exist_ok=True)
BASE = f"{ORIGIN}/api/v1"
TODAY = datetime.now(timezone(timedelta(hours=8))).date()
MONDAY = TODAY - timedelta(days=TODAY.weekday())
FIRST, SECOND, CLOUD, DEADLINE, LATE = [
    (MONDAY + timedelta(days=offset)).isoformat() for offset in range(1, 6)
]


def data(response):
    assert response.ok, (response.url.split("?")[0], response.status)
    return response.json()["data"]


def open_week(page, route):
    page.goto(ORIGIN + route)
    page.get_by_role("button", name="排期日历", exact=True).click()
    expect(page.get_by_role("heading", name="周排期")).to_be_visible()


def change_day(page, title, day):
    button = page.get_by_role("button", name=f"调整排期：{title}")
    button.focus()
    page.keyboard.press("Enter")
    dialog = page.get_by_role("dialog", name="调整排期")
    date = dialog.get_by_label("排期日期")
    expect(date).to_be_focused()
    date.fill(day)
    dialog.get_by_role("button", name="保存排期").press("Enter")
    expect(dialog).not_to_be_visible()


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    api = p.request.new_context()
    admin = data(api.post(f"{BASE}/auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    credentials = {"email": f"planner-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(api.post(f"{BASE}/admin/members", headers=admin_headers,
                  data={**credentials, "nickname": "周排期验收"}))
    account = data(context.request.post(f"{BASE}/auth/login", data=credentials))
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    task_id = f"task_{uuid4().hex}"
    title = "同步排期验收任务"

    def put(record, revision):
        return data(api.post(f"{BASE}/sync/commands", headers=headers, data={
            "operationId": uuid4().hex,
            "changes": [{"id": task_id, "expectedRevision": revision, "record": record}],
        }))

    def cloud_task():
        return next(row for row in data(api.get(f"{BASE}/sync/records", headers=headers))["records"]
                    if row["id"] == task_id)

    def wait_for_cloud(expected):
        for _ in range(65):
            row = cloud_task()
            if row["record"].get("scheduledDay") == expected:
                return row
            page.wait_for_timeout(200)
        raise AssertionError(f"Cloud did not receive expected date {expected}")

    put({"id": task_id, "type": "task", "title": title, "dueDate": DEADLINE,
         "subjectId": "other", "done": 0, "createdAt": int(datetime.now().timestamp() * 1000)}, 0)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    open_week(page, "/tasks")

    def task_in(day):
        return page.locator(f'.week-column[data-day="{day}"] li').filter(has_text=title)

    expect(task_in("")).to_be_visible()
    page.evaluate("""() => {
      window.plannerFrames = [];
      document.addEventListener('animationstart', event => {
        if (!event.animationName.startsWith('schedule-arrival')) return;
        const row = event.target;
        const track = () => {
          if (!row.isConnected || row.getAnimations().length === 0) return;
          window.plannerFrames.push(getComputedStyle(row).transform);
          requestAnimationFrame(track);
        };
        requestAnimationFrame(track);
      });
    }""")
    change_day(page, title, FIRST)
    expect(task_in(FIRST)).to_be_visible()
    page.wait_for_function("new Set(window.plannerFrames).size >= 3")
    frames = len(set(page.evaluate("window.plannerFrames")))
    synced = wait_for_cloud(FIRST)
    assert synced["record"]["dueDate"] == DEADLINE
    assert synced["record"]["originalScheduledDay"] == FIRST

    task_in(FIRST).locator(".task-grip").drag_to(page.locator(f'.week-column[data-day="{SECOND}"]'))
    expect(task_in(SECOND)).to_be_visible()
    wait_for_cloud(SECOND)
    page.get_by_role("button", name="撤销", exact=True).click()
    expect(task_in(FIRST)).to_be_visible()
    wait_for_cloud(FIRST)
    task_in(FIRST).locator(".task-grip").drag_to(page.locator(f'.week-column[data-day="{LATE}"]'))
    warning = page.get_by_role("dialog", name="调整排期")
    expect(warning).to_contain_text("晚于")
    page.keyboard.press("Escape")
    expect(warning).not_to_be_visible()
    expect(task_in(FIRST)).to_be_visible()
    page.screenshot(path=OUTPUT / "desktop-week.png", full_page=True)

    context.set_offline(True)
    change_day(page, title, SECOND)
    expect(task_in(SECOND)).to_be_visible()
    before = cloud_task()
    assert before["record"]["scheduledDay"] == FIRST
    put({**before["record"], "scheduledDay": CLOUD}, before["revision"])
    context.set_offline(False)
    conflict = page.locator(".cf-card").filter(has_text="同步冲突")
    expect(conflict).to_contain_text(f"本机 {SECOND}", timeout=20000)
    expect(conflict).to_contain_text(f"云端 {CLOUD}")
    conflict.get_by_role("button", name="用云端", exact=False).click()
    expect(task_in(CLOUD)).to_be_visible()
    open_week(page, "/tasks")
    expect(task_in(CLOUD)).to_be_visible()

    page.set_viewport_size({"width": 360, "height": 800})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    date_button = page.locator(".week-days button").nth(3)
    date_button.focus()
    page.keyboard.press("Enter")
    expect(task_in(CLOUD)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    assert task_in(CLOUD).evaluate("row => getComputedStyle(row).animationName") == "none"
    page.screenshot(path=OUTPUT / "mobile-week.png", full_page=True)
    task_in(CLOUD).get_by_role("button", name=title, exact=True).click()
    expect(page.locator(".task-schedule-summary")).to_contain_text("原定")
    expect(page.locator(".sheet").get_by_label("截止日期")).to_have_value(DEADLINE)

    guest = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    guest_page = guest.new_page()
    guest_page.on("pageerror", lambda error: errors.append(str(error)))
    guest_page.goto(ORIGIN + "/guest/tasks")
    guest_page.get_by_role("button", name="新建任务").click()
    guest_title = "游客本机排期"
    guest_page.locator(".sheet input[maxlength='200']").fill(guest_title)
    guest_page.get_by_role("button", name="保存", exact=True).click()
    expect(guest_page.locator(".sheet")).not_to_be_visible()
    guest_page.get_by_role("button", name="排期日历", exact=True).click()
    change_day(guest_page, guest_title, FIRST)
    open_week(guest_page, "/guest/tasks")
    guest_page.locator(".week-days button").nth(1).click()
    expect(guest_page.locator(f'.week-column[data-day="{FIRST}"]').get_by_text(guest_title)).to_be_visible()
    assert not errors, errors
    report = {"browser": browser.version, "keyboardSchedule": True, "dragAndUndo": True,
              "deadlineWarning": True, "distinctArrivalTransforms": frames, "desktopWidth": 1440,
              "mobileWidth": 360, "darkAndReducedMotion": True, "offlineWrite": True,
              "crossDeviceConflictWithBothDates": True, "cloudChoiceSurvivesReload": True,
              "originalDayAndDeadlineRetained": True, "guestScheduleSurvivesReload": True,
              "pageErrors": errors}
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
