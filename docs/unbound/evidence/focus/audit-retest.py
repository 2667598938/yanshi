import json
import os
import re
import secrets
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-focus-evidence"))
OUTPUT.mkdir(parents=True, exist_ok=True)


def verify(response):
    assert response.ok, (response.url, response.status)
    return response.json()["data"]


with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path="/usr/bin/chromium", args=["--no-sandbox"]
    )
    page = browser.new_page(
        viewport={"width": 1440, "height": 900}, color_scheme="light"
    )
    page.clock.install()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def response(path, method):
        return lambda res: (
            res.url.split("?")[0].endswith(path) and res.request.method == method
        )

    admin_credentials = {
        "email": os.environ["ADMIN_EMAIL"],
        "password": os.environ["ADMIN_PASSWORD"],
    }
    api = pw.request.new_context(base_url=ORIGIN)
    admin = verify(api.post("/api/v1/auth/login", data=admin_credentials))
    email, password = (
        f"focus-{secrets.token_hex(4)}@example.test",
        secrets.token_urlsafe(20),
    )
    verify(
        api.post(
            "/api/v1/admin/members",
            headers={"Authorization": "Bearer " + admin["access_token"]},
            data={"email": email, "password": password, "nickname": "界面验收"},
        )
    )
    page.goto(ORIGIN + "/focus", wait_until="domcontentloaded")
    if page.get_by_role("button", name="跳过动画").count():
        page.get_by_role("button", name="跳过动画").click()
    page.locator("#auth-email").fill(email)
    page.locator("#auth-password").fill(password)
    with page.expect_response(response("/api/v1/auth/login", "POST")) as login:
        page.locator(".primary-btn").click()
    token = verify(login.value)["access_token"]
    page.wait_for_url(re.compile(r"/(?:focus|onboarding)$"))
    if page.url.endswith("/onboarding"):
        page.get_by_role("button", name="跳过", exact=True).click()
        page.wait_for_url(ORIGIN + "/")
        page.goto(ORIGIN + "/focus", wait_until="domcontentloaded")
    focus = page.locator(".focus-hero .focus-object")
    expect(focus).to_have_attribute("data-object", "tomato")
    expect(focus.locator(".fruit-float .clock")).to_have_text("25:00")
    page.screenshot(path=OUTPUT / "tomato-desktop.png")
    mode = page.get_by_role("group", name="计时模式")
    for label, kind, time in [
        ("心流正向", "stopwatch", "00:00"),
        ("5分钟微起步", "micro", "05:00"),
        ("3小时全真模考", "mock", "3:00:00"),
        ("倒计时", "hourglass", "25:00"),
    ]:
        mode.get_by_role("button", name=label, exact=True).click()
        expect(focus).to_have_attribute("data-object", kind)
        expect(focus.locator(".clock")).to_have_text(time)
        focus.screenshot(path=OUTPUT / f"{kind}.png")

    page.locator("#learning-content").fill("隔离浏览器计时验证")
    with page.expect_response(response("/api/v1/timer/start", "POST")) as lease:
        page.locator(".start-btn").click()
    lease_id = verify(lease.value)["session_id"]
    expect(focus).to_have_attribute("data-phase", "focusing")
    grain = focus.locator(".grains circle").nth(4)
    page.wait_for_function(
        "document.querySelector('.focus-object').classList.contains('moving')"
    )
    first = grain.evaluate("el => getComputedStyle(el).transform")
    page.wait_for_timeout(140)
    second = grain.evaluate("el => getComputedStyle(el).transform")
    assert first != second
    focus.screenshot(path=OUTPUT / "sand-moving-1.png")
    page.wait_for_timeout(130)
    focus.screenshot(path=OUTPUT / "sand-moving-2.png")
    page.get_by_role("button", name="暂停", exact=True).click()
    expect(focus).to_have_attribute("data-phase", "paused")
    frozen = grain.evaluate("el => getComputedStyle(el).transform")
    page.wait_for_timeout(220)
    assert grain.evaluate("el => getComputedStyle(el).transform") == frozen
    page.reload(wait_until="domcontentloaded")
    expect(focus).to_have_attribute("data-object", "hourglass")
    expect(focus).to_have_attribute("data-phase", "paused")
    page.get_by_role("button", name="继续", exact=True).click()
    expect(focus).to_have_attribute("data-phase", "focusing")
    page.wait_for_function(
        "document.querySelector('.focus-object').classList.contains('moving')"
    )
    page.wait_for_timeout(1100)
    page.get_by_role("button", name="结束", exact=True).click()
    dialog = page.get_by_role("dialog", name="结束这次专注？")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("button", name="继续专注")).to_be_focused()
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page.get_by_role("button", name="结束", exact=True)).to_be_focused()
    page.keyboard.press("Enter")
    with page.expect_response(response("/api/v1/timer/release", "POST")) as released:
        page.get_by_role("button", name="记录并结束（按实际时长）").click()
    verify(released.value)
    expect(page.locator(".result-object")).to_have_attribute("data-object", "hourglass")
    expect(focus).to_have_attribute("data-object", "rest")
    page.get_by_role("button", name="完成", exact=True).click()
    review = page.get_by_role("button", name="跳过复盘")
    if review.is_visible():
        review.click()
    focus.screenshot(path=OUTPUT / "rest-cup.png")
    page.get_by_role("button", name="跳过休息").click()
    page.locator(".more-toggle").click()
    page.get_by_role("button", name="自定义", exact=True).click()
    custom = page.locator(".more-settings input[type=number]")
    custom.fill("5")
    page.get_by_role("button", name="确定", exact=True).click()
    mode.get_by_role("button", name="番茄钟", exact=True).click()
    expect(focus.locator(".clock")).to_have_text("05:00")
    with page.expect_response(response("/api/v1/timer/start", "POST")) as natural_start:
        page.locator(".start-btn").click()
    natural_id = verify(natural_start.value)["session_id"]
    with page.expect_response(
        response("/api/v1/timer/release", "POST")
    ) as natural_release:
        page.clock.fast_forward(300_800)
    verify(natural_release.value)
    expect(focus).to_have_attribute("data-phase", "settling")
    page.locator('.desktop-link[href="/"]').evaluate("node => node.click()")
    page.wait_for_url(ORIGIN + "/")
    page.locator('.desktop-link[href="/focus"]').click()
    page.wait_for_url("**/focus")
    expect(review).to_be_visible()
    expect(review).to_be_focused()
    page.keyboard.press("Escape")
    expect(review).to_have_count(0)
    expect(focus).to_have_attribute("data-object", "rest")
    page.get_by_role("button", name="跳过休息").click()
    page.set_viewport_size({"width": 390, "height": 844})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    mode.get_by_role("button", name="番茄钟", exact=True).click()
    expect(focus).to_have_attribute("data-object", "tomato")
    assert page.evaluate("document.documentElement.scrollWidth") == 390
    assert (
        focus.locator(".fruit-float").evaluate(
            "el => getComputedStyle(el).animationName"
        )
        == "none"
    )
    dark_contrast = page.locator(".cfg-label").first.evaluate("""el => {
      const tone = (text) => text.match(/\d+(?:\.\d+)?/g).map(Number).slice(0,3)
        .map(x => x / 255).map(x => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4)
        .reduce((sum,x,i) => sum + x * [.2126,.7152,.0722][i], 0);
      const fg = tone(getComputedStyle(el).color);
      const bg = tone(getComputedStyle(el.closest('.card')).backgroundColor);
      return (Math.max(fg,bg) + .05) / (Math.min(fg,bg) + .05);
    }""")
    assert dark_contrast >= 4.5, dark_contrast
    page.screenshot(path=OUTPUT / "tomato-mobile-dark.png", full_page=True)
    assert not errors, errors
    session_snapshot = None
    for _ in range(18):
        data = verify(
            api.get(
                "/api/v1/sync/records", headers={"Authorization": "Bearer " + token}
            )
        )
        try:
            session_snapshot = next(
                value for value in data["records"] if value.get("id") == lease_id
            )
            natural_snapshot = next(
                value["record"]
                for value in data["records"]
                if value.get("id") == natural_id
            )
        except (KeyError, StopIteration):
            page.wait_for_timeout(500)
        else:
            break
    assert session_snapshot is not None, data.keys()
    assert "visualMode" not in json.dumps(session_snapshot)
    natural_snapshot = next(
        row["record"] for row in data["records"] if row["id"] == natural_id
    )
    assert (
        natural_snapshot["actualSec"] == 300 and natural_snapshot["mode"] == "timer"
    ), {
        k: natural_snapshot.get(k)
        for k in ("actualSec", "mode", "status", "conflict_flag", "validation_issue")
    }
    assert "visualMode" not in natural_snapshot
    report = {
        "browser": browser.version,
        "objects": ["tomato", "hourglass", "stopwatch", "micro", "mock", "rest"],
        "sandChanged": [first, second],
        "sandPaused": frozen,
        "reloadPreservedObjectAndPause": True,
        "leaseStartedAndReleased": True,
        "sessionSyncedWithoutVisualMode": True,
        "restCup": True,
        "tomatoNaturalFinishSeconds": 300,
        "dark390NoOverflow": True,
        "darkLabelContrast": round(dark_contrast, 2),
        "keyboardModalFocusAndCancel": True,
        "reviewAvailableAfterRouteChange": True,
        "reducedMotion": True,
        "pageErrors": errors,
    }
    (OUTPUT / "run.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(report, ensure_ascii=False))
