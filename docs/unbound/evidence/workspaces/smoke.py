import json
import os
import secrets
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

origin = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
output = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-home-evidence"))
output.mkdir(parents=True, exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path="/usr/bin/chromium", args=["--no-sandbox"]
    )
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    credentials = {
        "email": os.environ["ADMIN_EMAIL"],
        "password": os.environ["ADMIN_PASSWORD"],
    }
    admin_response = context.request.post(
        origin + "/api/v1/auth/login", data=credentials
    )
    assert admin_response.ok
    token = admin_response.json()["data"]["access_token"]
    member = {
        "email": f"space-{secrets.token_hex(4)}@example.test",
        "password": secrets.token_urlsafe(20),
        "nickname": "空间验收",
    }
    new_member = context.request.post(
        origin + "/api/v1/admin/members",
        data=member,
        headers={"Authorization": "Bearer " + token},
    )
    assert new_member.ok
    context.clear_cookies()
    page.goto(origin + "/spaces", wait_until="domcontentloaded")
    skip = page.get_by_role("button", name="跳过动画")
    if skip.is_visible():
        skip.click()
    page.wait_for_url("**/login?**")
    page.locator("#auth-email").fill(member["email"])
    page.locator("#auth-password").fill(member["password"])
    page.locator(".primary-btn").click()
    page.wait_for_url("**/spaces")
    expect(page.get_by_role("heading", name="学习空间")).to_be_visible()
    expect(page.get_by_text("暂未开放", exact=True)).to_be_visible()
    orbit = page.locator(".orbits")
    needle = page.locator(".compass-needle")
    page.wait_for_function(
        "document.querySelectorAll('.space-art.allow-motion').length === 2"
    )
    take_transform = lambda selector: selector.evaluate(
        "node => getComputedStyle(node).transform"
    )
    first = [take_transform(x) for x in (orbit, needle)]
    page.wait_for_timeout(290)
    second = [take_transform(x) for x in (orbit, needle)]
    assert all(a != b for a, b in zip(first, second, strict=True))
    page.screenshot(path=output / "spaces-desktop.png")
    page.set_viewport_size({"width": 390, "height": 844})
    page.emulate_media(reduced_motion="reduce")
    assert page.evaluate("document.documentElement.scrollWidth") == 390
    assert orbit.evaluate("node => getComputedStyle(node).animationName") == "none"
    page.screenshot(path=output / "spaces-mobile.png", full_page=True)
    page.get_by_role("link", name="考研 备考计划").focus()
    page.keyboard.press("Enter")
    page.wait_for_url(origin + "/")
    expect(page.locator(".home-dream-school + .focus-card")).to_be_visible()
    expect(page.locator(".exam-strip")).to_be_visible()
    expect(page.get_by_role("link", name="AI 助教").last).to_be_visible()
    page.locator(".home-more summary").click()
    expect(page.get_by_role("heading", name="今日任务")).to_be_visible()
    page.locator(".home-more summary").click()
    page.screenshot(path=output / "home-mobile.png", full_page=True)
    page.get_by_role("button", name="开始学习").click()
    page.wait_for_url("**/focus")
    expect(page.locator(".focus-hero .focus-object")).to_have_attribute(
        "data-object", "tomato"
    )
    assert not errors, errors
    report = {
        "browser": browser.version,
        "unauthenticatedRouteGuard": True,
        "orbits": [first[0], second[0]],
        "compass": [first[1], second[1]],
        "mobileNoOverflow": True,
        "reducedMotion": True,
        "keyboardSpaceEntry": True,
        "homeFeaturesReachable": True,
        "homeToTomato": True,
        "pageErrors": errors,
    }
    (output / "run.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(report, ensure_ascii=False))
