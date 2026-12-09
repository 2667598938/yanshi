import json
import os
import secrets
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

origin = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
output = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-stats-evidence"))
output.mkdir(parents=True, exist_ok=True)
records = [
    ("unit-a", "数学", "导数习题", 25, 0),
    ("unit-b", "英语", "长难句", 15, 1),
    ("unit-c", "数学", "线性代数", 45, 9),
]
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path="/usr/bin/chromium", args=["--no-sandbox"]
    )
    api = pw.request.new_context(base_url=origin)
    admin = api.post(
        "/api/v1/auth/login",
        data={
            "email": os.environ["ADMIN_EMAIL"],
            "password": os.environ["ADMIN_PASSWORD"],
        },
    )
    assert admin.ok
    member = {
        "email": f"stats-{secrets.token_hex(4)}@example.test",
        "password": secrets.token_urlsafe(20),
        "nickname": "统计验收",
    }
    make = api.post(
        "/api/v1/admin/members",
        data=member,
        headers={"Authorization": "Bearer " + admin.json()["data"]["access_token"]},
    )
    assert make.ok
    seeded_login = api.post(
        "/api/v1/auth/login",
        data={"email": member["email"], "password": member["password"]},
    )
    assert seeded_login.ok
    headers = {"Authorization": "Bearer " + seeded_login.json()["data"]["access_token"]}
    now = int(time.time() * 1000)
    today_sample = now - 90 * 60_000
    changes = []
    # Subject rows and real normalized sessions go through the normal sync endpoint.
    for subject_id, subject, color in [
        ("math-test", "数学", "#4767bb"),
        ("english-test", "英语", "#bc586d"),
    ]:
        changes.append(
            {
                "id": subject_id,
                "expectedRevision": 0,
                "record": {
                    "id": subject_id,
                    "type": "subject",
                    "name": subject,
                    "color": color,
                    "icon": "BookOpen",
                },
            }
        )
    for record_id, subject, label, minutes, days_ago in records:
        end = today_sample - days_ago * 86400_000
        changes.append(
            {
                "id": record_id,
                "expectedRevision": 0,
                "record": {
                    "id": record_id,
                    "type": "session",
                    "mode": "timer",
                    "status": "done",
                    "learningContent": label,
                    "subjectId": "math-test" if subject == "数学" else "english-test",
                    "paused": False,
                    "pauseAccum": 0,
                    "plannedMin": minutes,
                    "startedAt": end - minutes * 60_000,
                    "endedAt": end,
                    "deviceId": "stats-test",
                },
            }
        )
    synced = api.post(
        "/api/v1/sync/commands",
        data={"operationId": secrets.token_hex(9), "changes": changes},
        headers=headers,
    )
    assert synced.ok, synced.json().get("message")
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(origin + "/stats", wait_until="domcontentloaded")
    if page.get_by_role("button", name="跳过动画").is_visible():
        page.get_by_role("button", name="跳过动画").click()
    page.locator("#auth-email").fill(member["email"])
    page.locator("#auth-password").fill(member["password"])
    page.locator(".primary-btn").click()
    page.wait_for_url("**/stats")
    expect(page.locator(".ov-num").first).to_have_text("1 小时 25 分")
    panel = page.locator("#stats-content")
    expect(panel.locator(".pie-slice")).to_have_count(1)
    panel.get_by_role("button", name="导数习题", exact=False).click()
    expect(panel.locator(".content-pie-center")).to_contain_text("导数习题")
    page.screenshot(path=output / "statistics-desktop.png", full_page=True)
    trend = page.locator("#stats-trend")
    chart = trend.locator(".trend-chart")
    chart.evaluate("chart => chart.scrollIntoView({ block: 'center', behavior: 'instant' })")
    expect(chart).to_have_attribute("data-motion", "visible")
    line = chart.locator(".trend-line")
    before = line.get_attribute("d")
    line.evaluate("""node => {
      window.trendFrames = [{path: node.getAttribute('d'), at: performance.now()}];
      const observer = new MutationObserver(() => {
        const path = node.getAttribute('d');
        if (path !== window.trendFrames.at(-1).path) {
          window.trendFrames.push({path, at: performance.now()});
        }
      });
      observer.observe(node, {attributes: true, attributeFilter: ['d']});
      window.stopTrendCapture = () => observer.disconnect();
    }""")
    trend.get_by_role("combobox", name="趋势科目").select_option("english-test")
    page.wait_for_function("""() => window.trendFrames.length >= 3
      && performance.now() - window.trendFrames[0].at >= 500
      && performance.now() - window.trendFrames.at(-1).at >= 120""")
    samples = page.evaluate("window.trendFrames.map(frame => frame.path)")
    page.evaluate("window.stopTrendCapture()")
    during, after = samples[len(samples) // 2], samples[-1]
    assert len({before, during, after}) == 3
    slider = trend.get_by_role("slider", name="查看周投入")
    slider.focus()
    slider.press("ArrowLeft")
    assert slider.get_attribute("aria-valuetext")
    trend.screenshot(path=output / "trend-transition.png")
    page.set_viewport_size({"width": 390, "height": 844})
    page.emulate_media(reduced_motion="reduce")
    assert page.evaluate("document.documentElement.scrollWidth") == 390
    trend.get_by_role("combobox", name="趋势科目").select_option("")
    expect(line).to_have_attribute("d", before)
    page.screenshot(path=output / "statistics-mobile.png", full_page=True)
    assert not errors, errors
    report = {
        "browser": browser.version,
        "realSyncedMinutes": 85,
        "donutSelection": True,
        "lineShapeSamples": [before, during, after],
        "distinctLineShapes": len(set(samples)),
        "keyboardWeekCursor": True,
        "reducedMotion": True,
        "mobileNoOverflow": True,
        "pageErrors": errors,
    }
    (output / "run.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(report, ensure_ascii=False))
