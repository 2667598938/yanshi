"""Exercise real route search as an isolated learner, visitor and administrator."""
import json
import os
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ROOT = os.getenv("UNBOUND_WEB", "http://127.0.0.1:3001")
API = f"{ROOT}/api/v1"
OUTPUT = Path(os.getenv("UNBOUND_EVIDENCE", "/tmp/unbound-page-search"))
OUTPUT.mkdir(parents=True, exist_ok=True)
VIEWPORTS = [(1920, 1080), (1440, 900), (1280, 800), (1024, 768), (768, 1024), (390, 844), (360, 800)]


def data(response):
    assert response.ok, (response.url, response.status)
    return response.json()["data"]


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    admin_context = browser.new_context(viewport={"width": 1440, "height": 900})
    admin = data(admin_context.request.post(f"{API}/auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    learner_credentials = {"email": f"search-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(admin_context.request.post(f"{API}/admin/members", headers={"Authorization": f"Bearer {admin['access_token']}"},
                                    data={**learner_credentials, "nickname": "页面搜索验收"}))
    learner = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light", has_touch=True)
    data(learner.request.post(f"{API}/auth/login", data=learner_credentials))
    page = learner.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(ROOT + "/tasks")
    open_button = page.get_by_role("button", name="页面搜索", exact=True)
    dialog = page.get_by_role("dialog", name="页面搜索")
    field = dialog.get_by_role("combobox")
    expect(open_button).to_be_visible()
    open_button.focus()
    page.evaluate("""() => {
      window.openingFrames = [];
      document.addEventListener('animationstart', event => {
        if (!event.animationName.startsWith('reveal-search')) return;
        const target = event.target;
        const frame = (time) => {
          if (!target.open || !target.getAnimations().length) return;
          window.openingFrames.push([time, getComputedStyle(target).clipPath]);
          requestAnimationFrame(frame);
        };
        requestAnimationFrame(frame);
      });
    }""")
    page.keyboard.press("Control+k")
    expect(field).to_be_focused()
    page.wait_for_function("new Set(window.openingFrames.map(frame => frame[1])).size >= 3")
    frames = page.evaluate("window.openingFrames")
    field.fill("服务商")
    expect(dialog.get_by_role("status")).to_have_text("没有匹配的页面")
    field.fill(" /tasks ")
    expect(dialog.get_by_role("option", name="任务计划 /tasks")).to_be_visible()
    field.fill("热力图")
    expect(dialog.get_by_role("option", name="统计 /stats")).to_be_visible()
    field.press("Enter")
    page.wait_for_url(ROOT + "/stats")
    expect(page.locator("#main-content")).to_be_focused()
    expect(dialog).to_have_count(0)

    for _ in range(3):
        open_button.click()
        expect(field).to_be_focused()
        field.press("Escape")
        expect(open_button).to_be_focused()
    open_button.click()
    field.fill("错题")
    options = dialog.get_by_role("option")
    expect(options.first).to_have_attribute("aria-selected", "true")
    field.press("ArrowDown")
    expect(options.nth(1)).to_have_attribute("aria-selected", "true")
    field.press("ArrowUp")
    expect(options.first).to_have_attribute("aria-selected", "true")
    field.fill("")

    for width, height in VIEWPORTS:
        page.set_viewport_size({"width": width, "height": height})
        bounding = dialog.bounding_box()
        assert 0 <= bounding["x"] <= bounding["x"] + bounding["width"] <= width
        assert page.evaluate("document.documentElement.scrollWidth") == width
        if width in [1440, 390]:
            page.screenshot(path=OUTPUT / f"search-light-{width}x{height}.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    assert dialog.evaluate("el => getComputedStyle(el).animationName") == "none"
    assert dialog.evaluate("el => getComputedStyle(el).colorScheme") == "dark"
    page.screenshot(path=OUTPUT / "search-dark-1440x900.png")
    field.press("Escape")
    page.set_viewport_size({"width": 390, "height": 844})
    open_button.tap()
    field.fill("番茄钟")
    dialog.get_by_role("option", name="专注与模考 /focus").click()
    page.wait_for_url(ROOT + "/focus")
    expect(dialog).to_have_count(0)

    failure_context = browser.new_context(service_workers="block", reduced_motion="reduce")
    data(failure_context.request.post(f"{API}/auth/login", data=learner_credentials))
    failure_page = failure_context.new_page()
    failure_page.route("**/assets/MessagesView-*.js", lambda route: route.abort())
    failure_page.goto(ROOT + "/tasks")
    failure_page.get_by_role("button", name="页面搜索", exact=True).click()
    failure_search = failure_page.get_by_role("dialog", name="页面搜索")
    failure_field = failure_search.get_by_role("combobox")
    failure_field.fill("消息中心")
    failure_field.press("Enter")
    expect(failure_search.get_by_role("alert")).to_have_text("页面加载失败。")
    failure_page.unroute("**/assets/MessagesView-*.js")
    failure_search.get_by_role("link", name="重新打开页面").click()
    failure_page.wait_for_url(ROOT + "/messages")
    expect(failure_page.locator("#main-content")).to_be_visible()

    admin_page = admin_context.new_page()
    admin_page.goto(ROOT + "/admin")
    admin_page.get_by_role("button", name="页面搜索", exact=True).click()
    admin_search = admin_page.get_by_role("dialog", name="页面搜索")
    admin_field = admin_search.get_by_role("combobox")
    admin_field.fill("番茄钟")
    expect(admin_search.get_by_role("status")).to_have_text("没有匹配的页面")
    admin_field.fill("模型 服务商")
    expect(admin_search.get_by_role("option", name="AI 管理 /admin/ai")).to_be_visible()
    admin_field.fill("装修")
    admin_field.press("Enter")
    admin_page.wait_for_url(ROOT + "/admin/appearance")
    expect(admin_search).to_have_count(0)

    guest = browser.new_page(reduced_motion="reduce")
    guest.goto(ROOT + "/guest/tasks")
    expect(guest.get_by_role("button", name="排期日历")).to_be_visible()
    guest.keyboard.press("Control+k")
    expect(guest.get_by_role("dialog", name="页面搜索")).to_have_count(0)
    assert not errors, errors

    (OUTPUT / "run.json").write_text(json.dumps({
        "browser": browser.version, "viewports": VIEWPORTS, "learnerNavigation": ["/stats", "/focus"],
        "adminNavigation": "/admin/appearance", "unauthorizedPagesExcluded": True,
        "guestShortcutDisabled": True, "mobileTouch": True, "recoveredFromFailedChunk": True, "repeatedOpenAndCancel": True, "reducedMotion": "passed",
        "clipPathSamples": frames, "pageErrors": errors,
    }, ensure_ascii=False, indent=2) + "\n")
