"""Verify the daily planning budget with Chromium and the isolated sync API."""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-task-day-budget"))
OUTPUT.mkdir(parents=True, exist_ok=True)
BASE = f"{ORIGIN}/api/v1"
NOW = datetime.now(timezone(timedelta(hours=8)))
TODAY = NOW.date().isoformat()
TOMORROW = (NOW.date() + timedelta(days=1)).isoformat()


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
    credentials = {"email": f"budget-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(api.post(f"{BASE}/admin/members",
                  headers={"Authorization": f"Bearer {admin['access_token']}"},
                  data={**credentials, "nickname": "预算验收"}))
    account = data(context.request.post(f"{BASE}/auth/login", data=credentials))
    headers = {"Authorization": f"Bearer {account['access_token']}"}

    def put(records):
        return data(api.post(f"{BASE}/sync/commands", headers=headers, data={
            "operationId": uuid4().hex,
            "changes": [{"id": record["id"], "expectedRevision": revision, "record": record}
                        for record, revision in records],
        }))

    seeds = [
        ("今日已排题目", TODAY, TOMORROW, 150),
        ("需要估时的计划", TODAY, TOMORROW, 0),
        ("只有截止日期的任务", "", TODAY, 200),
        ("明日已排题目", TOMORROW, TOMORROW, 60),
    ]
    put([({"id": f"task_{uuid4().hex}", "type": "task", "title": title, "scheduledDay": day,
           "dueDate": due, "estimatedMin": estimate, "createdAt": int(NOW.timestamp() * 1000),
           "subjectId": "other", "done": 0}, 0) for title, day, due, estimate in seeds])
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    panel = page.get_by_role("region", name="当日计划负荷")

    def open_day():
        page.goto(f"{ORIGIN}/tasks?schedule={TODAY}")
        page.get_by_role("button", name="日视图").click()
        expect(panel).to_be_visible()

    def wait_for_cloud(minutes):
        for _ in range(65):
            snapshot = data(api.get(f"{BASE}/sync/records", headers=headers))["records"]
            row = next((row for row in snapshot if row["id"] == "learning-settings"), None)
            if row and row["record"]["value"].get("planningBudgetMin") == minutes:
                return row
            page.wait_for_timeout(200)
        raise AssertionError(f"Cloud did not receive budget {minutes}")

    def save(minutes, button):
        panel.get_by_role("button", name=button).press("Enter")
        field = panel.get_by_label("每日时间预算（分钟）")
        expect(field).to_be_focused()
        field.fill(str(minutes))
        field.press("Enter")
        expect(panel.get_by_text("已保存每日时间预算")).to_be_visible()
        expect(panel.get_by_role("button", name="调整预算")).to_be_focused()

    open_day()
    expect(panel).to_contain_text("已估用时 150 分钟")
    expect(panel).to_contain_text("每日预算 未设置")
    expect(panel).to_contain_text("1 项待估时")
    expect(panel).not_to_contain_text("超出预算")
    save(120, "设置预算")
    expect(panel).to_contain_text("超出预算 30 分钟")
    wait_for_cloud(120)
    page.screenshot(path=OUTPUT / "desktop-over-budget.png", full_page=True)

    page.evaluate("""() => {
      window.budgetFrames = [];
      document.addEventListener('transitionrun', event => {
        if (event.propertyName !== 'transform' || !event.target.closest('.budget-track')) return;
        const bar = event.target;
        const track = () => {
          if (!bar.isConnected || !bar.getAnimations().length) return;
          const transform = new DOMMatrix(getComputedStyle(bar).transform);
          window.budgetFrames.push(Math.round(transform.a * 1000) / 1000);
          requestAnimationFrame(track);
        };
        requestAnimationFrame(track);
      });
    }""")
    page.get_by_role("button", name="后一天").press("Enter")
    expect(panel).to_contain_text("已估用时 60 分钟")
    expect(panel).to_contain_text("按已估剩余 60 分钟")
    expect(panel).not_to_contain_text("待估时")
    page.wait_for_function("new Set(window.budgetFrames).size >= 4")
    frames = page.evaluate("[...new Set(window.budgetFrames)]")
    page.get_by_role("button", name="前一天").press("Enter")
    expect(panel).to_contain_text("超出预算 30 分钟")

    context.set_offline(True)
    save(210, "调整预算")
    expect(panel).to_contain_text("按已估剩余 60 分钟")
    row = wait_for_cloud(120)
    value = {**row["record"]["value"], "planningBudgetMin": 180}
    put([({**row["record"], "value": value}, row["revision"])])
    context.set_offline(False)
    conflict = page.get_by_role("dialog").filter(has_text="同步冲突")
    expect(conflict).to_contain_text("本机 210 分钟", timeout=20000)
    expect(conflict).to_contain_text("云端 180 分钟")
    conflict.get_by_role("button", name="用云端", exact=False).click()
    expect(panel).to_contain_text("按已估剩余 30 分钟")
    open_day()
    expect(panel).to_contain_text("每日预算 180 分钟")
    page.set_viewport_size({"width": 360, "height": 800})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    page.get_by_role("button", name="调整预算").click()
    expect(panel.get_by_label("每日时间预算（分钟）")).to_be_focused()
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    assert panel.locator(".budget-track i").evaluate("bar => getComputedStyle(bar).transitionProperty") == "none"
    page.screenshot(path=OUTPUT / "mobile-budget-dark.png", full_page=True)
    panel.get_by_role("button", name="清除").click()
    expect(panel).to_contain_text("每日预算 未设置")
    wait_for_cloud(0)

    guest = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    guest_page = guest.new_page()
    guest_page.on("pageerror", lambda error: errors.append(str(error)))
    guest_page.goto(ORIGIN + "/guest/tasks")
    guest_page.get_by_role("button", name="排期日历").click()
    guest_page.get_by_role("button", name="日视图").click()
    guest_panel = guest_page.get_by_role("region", name="当日计划负荷")
    guest_panel.get_by_role("button", name="设置预算").click()
    guest_panel.get_by_label("每日时间预算（分钟）").fill("75")
    guest_panel.get_by_role("button", name="保存预算").click()
    expect(guest_panel).to_contain_text("每日预算 75 分钟")
    guest_page.reload()
    guest_page.get_by_role("button", name="排期日历").click()
    guest_page.get_by_role("button", name="日视图").click()
    expect(guest_panel).to_contain_text("每日预算 75 分钟")
    wait_for_cloud(0)
    assert not errors, errors
    report = {"browser": browser.version, "desktopWidth": 1440, "mobileWidth": 360,
              "unsetBudgetAndUnknownEstimatesAreExplicit": True, "onlyScheduledTasksCount": True,
              "budgetAndClearSynced": True, "offlineConflictAndCloudReload": True,
              "budgetFillScaleSamples": frames, "darkAndReducedMotion": True,
              "guestBudgetPersistsLocally": True, "pageErrors": errors}
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
