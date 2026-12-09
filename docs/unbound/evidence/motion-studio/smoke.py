"""Exercise the standalone Motion Studio against the production Vite build."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = os.getenv("UNBOUND_WEB", "http://127.0.0.1:3001")
URL = f"{ROOT}/motion-studio.html"
OUTPUT = Path(os.getenv("UNBOUND_EVIDENCE", "/tmp/unbound-motion-studio"))
OUTPUT.mkdir(parents=True, exist_ok=True)
VIEWPORTS = [(1920, 1080), (1440, 900), (1280, 800), (1024, 768), (768, 1024), (390, 844), (360, 800)]
MODES = [
    ("番茄钟", "tomato", ".liquid-height", "harvest"),
    ("沙漏", "hourglass", ".grains", "glass-settle"),
    ("机械秒表", "stopwatch", ".second-hand", "needle-lock"),
    ("微起步蜡烛", "micro", ".flame", "smoke-reveal"),
    ("模考座钟", "mock", ".exam-time", "display-lock"),
    ("休息咖啡杯", "rest", ".steam", "steam-release"),
]

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1440, "height": 900}, color_scheme="light")
    errors = []
    business = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("request", lambda req: business.append(req.url) if "/api/" in req.url else None)
    page.goto(URL)
    slider = page.get_by_role("slider", name="时间轴")
    object_view = page.locator(".focus-object")

    def seek(value):
        slider.evaluate("(el, value) => { el.value = value; el.dispatchEvent(new Event('input')); }", value)

    def elapsed():
        return float(slider.input_value())

    stages = {}
    for name, kind, selector, ending in MODES:
        page.get_by_role("button", name=name).click()
        expect(object_view).to_have_attribute("data-object", kind)
        expect(object_view.locator(selector)).to_be_attached()
        seek(1800)
        first_time = object_view.get_attribute("aria-label")
        seek(4800)
        assert object_view.get_attribute("aria-label") != first_time
        page.get_by_role("button", name="结算 · 7.2 秒").click()
        expect(object_view).to_have_attribute("data-phase", "restReady" if kind == "rest" else "settling")
        seek(7460)
        assert object_view.evaluate("(obj, ending) => obj.getAnimations({subtree: true}).some(animation => animation.animationName.startsWith(ending) && Math.abs(animation.currentTime - 260) < 1)", ending)
        stages[kind] = ending

    page.get_by_role("button", name="番茄钟").click()
    seek(1800)
    before = object_view.locator(".liquid-height").get_attribute("transform")
    seek(5400)
    assert object_view.locator(".liquid-height").get_attribute("transform") != before
    page.get_by_role("button", name="下一帧").press("Enter")
    assert 5416 < elapsed() < 5417
    page.get_by_role("button", name="上一帧").press("Enter")
    assert abs(elapsed() - 5400) < 0.01
    page.get_by_role("button", name="重播").click()
    page.wait_for_function("Number(document.querySelector('.timeline-scrub input').value) > 200")
    page.get_by_role("button", name="暂停").click()
    paused = elapsed()
    offset = object_view.locator(".liquid-height").get_attribute("transform")
    page.wait_for_timeout(210)
    assert elapsed() == paused
    assert object_view.locator(".liquid-height").get_attribute("transform") == offset
    page.get_by_role("button", name="播放", exact=True).click()
    page.wait_for_function("(paused) => Number(document.querySelector('.timeline-scrub input').value) > paused", arg=paused)
    page.get_by_role("button", name="暂停").click()

    page.get_by_label("搜索动画").fill("sonic")
    expect(page.get_by_text("没有匹配的动画")).to_be_visible()
    page.get_by_label("搜索动画").fill("FOCUS-SAND")
    expect(page.get_by_role("button", name="沙漏")).to_be_visible()
    expect(page.get_by_role("button", name="番茄钟")).to_have_count(0)
    page.get_by_label("搜索动画").fill("")
    page.get_by_label("速度").select_option("2")
    page.get_by_label("循环").check()
    seek(7800)
    page.get_by_role("button", name="播放", exact=True).click()
    page.wait_for_function("Number(document.querySelector('.timeline-scrub input').value) < 1000")
    page.get_by_role("button", name="暂停").click()
    page.get_by_label("循环").uncheck()
    for time in (800, 3800, 6900, 7430):
        seek(time)
        page.locator(".studio-stage").screenshot(path=OUTPUT / f"tomato-frame-{time}.png")
    seek(4750)
    for width, height in VIEWPORTS:
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth") == width
        expect(object_view).to_be_visible()
        if width in [1440, 390]:
            page.screenshot(path=OUTPUT / f"studio-light-{width}x{height}.png", full_page=True)

    page.set_viewport_size({"width": 1440, "height": 900})
    page.get_by_label("主题").select_option("dark")
    expect(page.locator(".studio-shell")).to_have_attribute("data-theme", "dark")
    page.screenshot(path=OUTPUT / "studio-dark-1440x900.png", full_page=True)
    page.get_by_label("宽度").select_option("390px")
    assert round(page.locator(".studio-stage").bounding_box()["width"]) == 390
    page.get_by_label("减少动态效果").check()
    assert object_view.evaluate("obj => obj.getAnimations({subtree: true}).length") == 0
    page.get_by_label("减少动态效果").uncheck()
    page.emulate_media(reduced_motion="reduce")
    assert object_view.evaluate("obj => obj.getAnimations({subtree: true}).length") == 0
    page.emulate_media(reduced_motion="no-preference")
    page.get_by_label("速度").select_option("2")
    page.get_by_role("button", name="采样本次播放").click()
    diagnostic = page.locator(".studio-diagnostics [role=status]")
    expect(diagnostic).to_be_visible(timeout=6500)
    metric = diagnostic.inner_text()
    assert "P95" in metric and "JS 堆" in metric
    assert elapsed() == 8000

    assert not errors, errors
    assert not business, business
    assert page.evaluate("localStorage.length === 0 && sessionStorage.length === 0")
    assert page.evaluate("async () => (await indexedDB.databases()).length === 0")

    # A previously installed app worker must still serve the correct app shell offline.
    nav = browser.new_page(reduced_motion="reduce")
    nav.goto(ROOT + "/guest/tasks")
    nav.wait_for_function("!!navigator.serviceWorker.controller", timeout=25000)
    nav.goto(URL)
    expect(nav.get_by_role("heading", name="Motion Studio")).to_be_visible()
    nav.context.set_offline(True)
    nav.goto(ROOT + "/guest/tasks")
    expect(nav.get_by_role("button", name="排期日历")).to_be_visible()

    (OUTPUT / "run.json").write_text(json.dumps({
        "browser": browser.version, "viewports": VIEWPORTS, "productionBuild": True,
        "sixObjectEndingTracks": stages, "performance": metric, "businessRequests": business,
        "browserStorageWrites": 0, "offlineShellStillWorks": True, "pageErrors": errors,
    }, ensure_ascii=False, indent=2) + "\n")
