"""Verify the statistics-to-week-planner link using real synchronized records."""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-stats-task-planning"))
OUTPUT.mkdir(parents=True, exist_ok=True)
BASE = f"{ORIGIN}/api/v1"
NOW = datetime.now(timezone(timedelta(hours=8)))
TODAY = NOW.date().isoformat()
YESTERDAY = (NOW.date() - timedelta(days=1)).isoformat()
END_MS = int(NOW.timestamp() * 1000)


def data(response):
    assert response.ok, (response.url.split("?")[0], response.status)
    return response.json()["data"]


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    api = p.request.new_context()
    admin = data(api.post(f"{BASE}/auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    credentials = {"email": f"stats-plan-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(api.post(f"{BASE}/admin/members", headers={"Authorization": f"Bearer {admin['access_token']}"},
                  data={**credentials, "nickname": "日详情验收"}))
    account = data(context.request.post(f"{BASE}/auth/login", data=credentials))
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    only_scheduled = "昨天排期今天截止"
    only_due = "昨天截止但没有排期"
    records = [
        {"type": "task", "title": only_scheduled, "scheduledDay": YESTERDAY, "dueDate": TODAY,
         "subjectId": "other", "done": 0, "createdAt": END_MS},
        {"type": "task", "title": only_due, "dueDate": YESTERDAY,
         "subjectId": "other", "done": 1, "doneAt": END_MS, "createdAt": END_MS},
        {"type": "session", "mode": "timer", "status": "done", "subjectId": "other",
         "paused": False, "pauseAccum": 0, "plannedMin": 25,
         "startedAt": END_MS - 25 * 60_000, "endedAt": END_MS, "deviceId": "stats-planner-smoke"},
    ]
    changes = []
    for record in records:
        record["id"] = f"{record['type']}_{uuid4().hex}"
        changes.append({"id": record["id"], "expectedRevision": 0, "record": record})
    data(api.post(f"{BASE}/sync/commands", headers=headers, data={
        "operationId": uuid4().hex, "changes": changes,
    }))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(ORIGIN + "/stats")
    detail = page.locator(".day-detail")
    expect(detail.get_by_role("link", name="当天截止 1 项（0 项已完成）")).to_be_visible()
    expect(detail.get_by_role("link", name="当天排期", exact=False)).to_have_count(0)
    page.get_by_label("查看日期", exact=True).fill(YESTERDAY)
    expect(detail.get_by_role("link", name="当天截止 1 项（1 项已完成）")).to_be_visible()
    destination = detail.get_by_role("link", name="当天排期 1 项")
    expect(destination).to_have_attribute("href", f"/tasks?schedule={YESTERDAY}")
    page.screenshot(path=OUTPUT / "statistics-day.png", full_page=True)
    destination.focus()
    page.keyboard.press("Enter")
    page.wait_for_url(f"**/tasks?schedule={YESTERDAY}")
    heading = page.get_by_role("heading", name="周排期")
    expect(heading).to_be_focused()
    column = page.locator(f'.week-column.selected[data-day="{YESTERDAY}"]')
    expect(column.get_by_text(only_scheduled, exact=True)).to_be_visible()
    expect(column.get_by_text(only_due, exact=True)).to_have_count(0)
    page.reload()
    expect(column.get_by_text(only_scheduled, exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") == 390
    page.screenshot(path=OUTPUT / "linked-week.png", full_page=True)
    page.goto(ORIGIN + "/tasks?schedule=2026-02-30")
    expect(page.get_by_role("button", name="列表", exact=True)).to_have_attribute("aria-pressed", "true")
    assert not errors, errors
    report = {"browser": browser.version, "width": 390, "countsIndependent": True,
              "keyboardLinkAndFocus": True, "linkedDateSurvivesReload": True,
              "invalidDateFallsBackToList": True, "pageErrors": errors}
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
