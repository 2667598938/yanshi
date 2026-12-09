"""Verify calendar completion and a linked focus session using the real APIs."""

import json
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-calendar-task-actions"))
OUTPUT.mkdir(parents=True, exist_ok=True)
BASE = f"{ORIGIN}/api/v1"
DAY = "2028-02-29"
DEADLINE = "2028-03-03"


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
    credentials = {"email": f"task-action-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(api.post(f"{BASE}/admin/members",
                  headers={"Authorization": f"Bearer {admin['access_token']}"},
                  data={**credentials, "nickname": "日历操作验收"}))
    account = data(context.request.post(f"{BASE}/auth/login", data=credentials))
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    task_id = f"task_{uuid4().hex}"
    title = "整理算法章节笔记"
    record = {"id": task_id, "type": "task", "title": title, "scheduledDay": DAY,
              "originalScheduledDay": DAY, "dueDate": DEADLINE, "estimatedMin": 30,
              "acceptCriteria": "写出三条要点", "subjectId": "other", "done": 0,
              "createdAt": int(datetime.now().timestamp() * 1000)}
    data(api.post(f"{BASE}/sync/commands", headers=headers, data={"operationId": uuid4().hex,
                  "changes": [{"id": task_id, "expectedRevision": 0, "record": record}]}))

    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def records():
        return data(api.get(f"{BASE}/sync/records", headers=headers))["records"]

    def cloud_completion(expected):
        for _ in range(65):
            task = next(row["record"] for row in records() if row["id"] == task_id)
            if task["done"] == expected:
                assert task["scheduledDay"] == DAY
                assert task["originalScheduledDay"] == DAY
                assert task["dueDate"] == DEADLINE
                assert bool(task.get("doneAt")) == bool(expected)
                return
            page.wait_for_timeout(200)
        raise AssertionError("Task completion did not synchronize")

    page.goto(f"{ORIGIN}/tasks?schedule={DAY}")
    page.get_by_role("button", name="月视图").click()
    row = page.locator(".week-column.selected li").filter(has_text=title)
    complete = row.get_by_role("button", name=f"完成任务：{title}")
    reopen = row.get_by_role("button", name=f"重开任务：{title}")
    begin_focus = row.get_by_role("button", name=f"为此任务专注：{title}")
    expect(begin_focus).to_be_visible()
    page.evaluate("""() => {
      window.checkFrames = [];
      document.addEventListener('animationstart', event => {
        if (!event.animationName.startsWith('task-check')) return;
        const mark = event.target;
        const track = () => {
          if (!mark.isConnected || !mark.getAnimations().length) return;
          window.checkFrames.push(getComputedStyle(mark).strokeDashoffset);
          requestAnimationFrame(track);
        };
        requestAnimationFrame(track);
      });
    }""")
    complete.press("Enter")
    expect(reopen).to_be_focused()
    expect(row).to_contain_text("已完成")
    expect(begin_focus).to_have_count(0)
    page.wait_for_function("new Set(window.checkFrames).size >= 3")
    frames = len(set(page.evaluate("window.checkFrames")))
    cloud_completion(1)
    page.screenshot(path=OUTPUT / "calendar-completed.png", full_page=True)
    reopen.press("Enter")
    expect(complete).to_be_focused()
    cloud_completion(0)

    page.set_viewport_size({"width": 360, "height": 800})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    complete.press("Enter")
    expect(reopen).to_be_focused()
    assert reopen.locator("svg path").evaluate("mark => getComputedStyle(mark).animationName") == "none"
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    cloud_completion(1)
    reopen.press("Enter")
    cloud_completion(0)

    begin_focus.press("Enter")
    page.wait_for_url(f"**/focus?taskId={task_id}*")
    expect(page.get_by_text(f"关联任务：{title}", exact=True)).to_be_visible()
    expect(page.get_by_text("做完的标准：写出三条要点", exact=True)).to_be_visible()
    expect(page.locator("#learning-content")).to_have_value(title)

    def endpoint(path):
        return lambda response: response.url.endswith(path) and response.request.method == "POST"

    with page.expect_response(endpoint("/api/v1/timer/start")) as lease:
        page.locator(".start-btn").press("Enter")
    session_id = data(lease.value)["session_id"]
    expect(page.locator(".focus-hero .focus-object")).to_have_attribute("data-phase", "focusing")
    page.wait_for_timeout(1350)
    page.get_by_role("button", name="结束", exact=True).click()
    with page.expect_response(endpoint("/api/v1/timer/release")) as released:
        page.get_by_role("button", name="记录并结束（按实际时长）").click()
    data(released.value)

    for _ in range(65):
        session = next((row["record"] for row in records() if row["id"] == session_id), None)
        if session:
            assert session["taskId"] == task_id
            break
        page.wait_for_timeout(200)
    else:
        raise AssertionError("Linked session did not synchronize")
    cloud_completion(0)
    page.go_back()
    page.wait_for_url(f"**/tasks?schedule={DAY}&period=month")
    expect(page.get_by_role("heading", name="月排期")).to_be_visible()
    expect(page.locator(f'.month-days [data-date="{DAY}"]')).to_have_attribute("aria-pressed", "true")
    expect(complete).to_be_visible()
    page.screenshot(path=OUTPUT / "mobile-calendar-return.png", full_page=True)
    assert not errors, errors

    report = {"browser": browser.version, "desktopWidth": 1440, "mobileWidth": 360,
              "keyboardCompletionAndReopen": True, "keyboardFocusRetained": True,
              "scheduleAndDeadlineRetainedOnToggle": True, "distinctCheckStrokeFrames": frames,
              "reducedMotion": True, "calendarDateAndPeriodRestored": True,
              "realFocusLeaseAndLinkedSession": True, "focusDoesNotCompleteTask": True,
              "pageErrors": errors}
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
