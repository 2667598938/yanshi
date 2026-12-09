"""Verify the temporary capacity panel against the actual planning and sync UI."""
import json
import os
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.getenv("UNBOUND_WEB", "http://127.0.0.1:3000")
BASE = f"{ORIGIN}/api/v1"
OUTPUT = Path(os.getenv("UNBOUND_EVIDENCE", "/tmp/unbound-calendar-capacity"))
OUTPUT.mkdir(parents=True, exist_ok=True)
DAY = "2028-02-29"
VIEWPORTS = [(1920, 1080), (1440, 900), (1280, 800), (1024, 768), (768, 1024), (390, 844), (360, 800)]


def data(response):
    assert response.ok, (response.url, response.status)
    return response.json()["data"]


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
    api = playwright.request.new_context()
    admin = data(api.post(f"{BASE}/auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    credentials = {"email": f"capacity-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(api.post(f"{BASE}/admin/members", headers={"Authorization": f"Bearer {admin['access_token']}"},
                  data={**credentials, "nickname": "排期验收"}))
    identity = data(context.request.post(f"{BASE}/auth/login", data=credentials))
    headers = {"Authorization": f"Bearer {identity['access_token']}"}

    def snapshot():
        return data(api.get(f"{BASE}/sync/records", headers=headers))["records"]

    ids = [f"task_{uuid4().hex}" for _ in range(2)]
    data(api.post(f"{BASE}/sync/commands", headers=headers, data={
        "operationId": uuid4().hex,
        "changes": [{"id": task_id, "expectedRevision": 0, "record": {
            "id": task_id, "type": "task", "scheduledDay": DAY, "originalScheduledDay": DAY,
            "dueDate": "2028-03-02", "createdAt": 1835308800000, "estimatedMin": minutes,
            "subjectId": "other", "done": 0, "title": title,
        }} for task_id, minutes, title in zip(ids, [170, 0], [
            "整理数据结构关键模型及错题复盘", "回看英语阅读精练笔记并归纳常见错误",
        ])],
    }))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{ORIGIN}/tasks?schedule={DAY}&period=day")
    panel = page.locator(".capacity-preview")
    button = panel.get_by_role("button", name="预览可排时间")
    result = panel.locator(".capacity-result")
    expect(page.get_by_text("已估用时 170 分钟")).to_be_visible()
    page.get_by_role("button", name="设置预算").click()
    page.get_by_label("每日时间预算（分钟）").fill("200")
    page.get_by_role("button", name="保存预算").click()
    for _ in range(70):
        before = snapshot()
        if any(row["id"] == "learning-settings" and row["record"]["value"]["planningBudgetMin"] == 200 for row in before):
            break
        page.wait_for_timeout(200)
    else:
        raise AssertionError("Budget did not synchronize")
    writes = []
    page.on("request", lambda request: writes.append(request.url)
            if request.method == "POST" and request.url.endswith("/sync/commands") else None)

    button.press("Enter")
    start = panel.get_by_role("group", name="学习时段").get_by_label("开始")
    end = panel.get_by_role("group", name="学习时段").get_by_label("结束")
    expect(start).to_be_focused()
    start.fill("09:00")
    end.fill("08:00")
    expect(panel.get_by_text("填写同一天的起止时间，结束须晚于开始。")).to_be_visible()
    assert result.locator(".capacity-number").count() == 0
    page.evaluate("""() => {
      window.timelineSample = [];
      const sample = duration => {
        const finish = performance.now() + duration;
        const frame = time => {
          const bar = document.querySelector('.timeline span');
          if (bar) window.timelineSample.push([time, new DOMMatrix(getComputedStyle(bar).transform).a]);
          if (time < finish) requestAnimationFrame(frame);
        };
        return new Promise(resolve => { requestAnimationFrame(frame); setTimeout(resolve, duration + 30); });
      };
      window.sampleTimeline = sample;
    }""")
    page.evaluate("() => { window.timelinePromise = window.sampleTimeline(340) }")
    end.fill("15:00")
    page.evaluate("window.timelinePromise")
    frames = page.evaluate("window.timelineSample")
    assert len({scale for _, scale in frames}) >= 3, frames

    for index, (begin, finish) in enumerate([("10:00", "11:00"), ("10:30", "11:30")], 1):
        panel.get_by_role("button", name="添加固定事项").click()
        field = panel.get_by_label(f"事项 {index} 开始")
        expect(field).to_be_focused()
        field.fill(begin)
        panel.get_by_label(f"事项 {index} 结束").fill(finish)
    slider = panel.get_by_role("slider")
    slider.press("Home")
    for _ in range(4):
        slider.press("ArrowRight")
    expect(result).to_contain_text("160 分钟")
    expect(result).to_contain_text("已排估时超出可排时间 10 分钟")
    expect(result).to_contain_text("可用 270 分钟 · 缓冲 40 分钟")
    expect(result).to_contain_text("1 项待估时")
    expect(result).to_contain_text("09:00–10:00")
    expect(result).to_contain_text("11:30–15:00")

    for width, height in VIEWPORTS:
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth") == width
        expect(result).to_be_visible()
        if width in [1440, 390]:
            page.screenshot(path=OUTPUT / f"capacity-light-{width}x{height}.png", full_page=True)

    page.set_viewport_size({"width": 1440, "height": 900})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    track = result.locator(".timeline span").first
    assert track.evaluate("bar => getComputedStyle(bar).animationName") == "none"
    assert track.evaluate("bar => parseFloat(getComputedStyle(bar).transitionDuration)") <= 0.001
    page.screenshot(path=OUTPUT / "capacity-dark-1440x900.png", full_page=True)

    context.set_offline(True)
    panel.get_by_role("button", name="移除事项 1").press("Enter")
    expect(result).to_contain_text("可用 300 分钟")
    context.set_offline(False)
    slider.press("Escape")
    expect(button).to_be_focused()
    expect(button).to_have_attribute("aria-expanded", "false")
    button.click()
    expect(start).to_have_value("")
    start.fill("09:00")
    page.get_by_role("button", name="后一天").press("Enter")
    expect(button).to_have_attribute("aria-expanded", "false")
    page.reload()
    page.get_by_role("button", name="日视图").click()
    expect(button).to_have_attribute("aria-expanded", "false")
    assert not writes, writes
    assert sorted(before, key=lambda row: row["id"]) == sorted(snapshot(), key=lambda row: row["id"])
    assert not errors, errors

    guest = browser.new_page(viewport={"width": 360, "height": 800})
    guest.goto(f"{ORIGIN}/guest/tasks")
    guest.get_by_role("button", name="排期日历").click()
    guest.get_by_role("button", name="日视图").click()
    guest.get_by_role("button", name="预览可排时间").click()
    expect(guest.get_by_text("每日预算 未设置")).to_be_visible()
    assert guest.evaluate("document.documentElement.scrollWidth") == 360

    (OUTPUT / "run.json").write_text(json.dumps({
        "browser": browser.version, "viewports": VIEWPORTS, "reducedMotion": "passed",
        "backendSnapshotUnchanged": True, "offlineEditing": True, "guest": True,
        "focusAndDraftReset": True, "distinctAnimationValues": len({scale for _, scale in frames}),
        "frameGapsMs": [round(b[0] - a[0], 2) for a, b in zip(frames, frames[1:])],
    }, ensure_ascii=False, indent=2) + "\n")
