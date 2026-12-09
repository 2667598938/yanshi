import os
import json
import statistics
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-brand-evidence"))
OUTPUT.mkdir(parents=True, exist_ok=True)
rows = []
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(
        executable_path="/usr/bin/chromium", args=["--no-sandbox"]
    )
    for width, height in [
        (1920, 1080),
        (1440, 900),
        (1280, 800),
        (1024, 768),
        (768, 1024),
        (390, 844),
        (360, 800),
    ]:
        for theme in ("light", "dark"):
            page = browser.new_page(
                viewport={"width": width, "height": height},
                color_scheme=theme,
                reduced_motion="reduce",
            )
            page.on("pageerror", lambda error: errors.append(str(error)))
            errors = []
            with page.expect_response(
                lambda response: "/api/v1/site/appearance" in response.url
            ) as appearance:
                page.goto(ORIGIN + "/login", wait_until="domcontentloaded")
            assert (
                appearance.value.ok
                and appearance.value.json()["data"]["config"]["brand_name"] == "Unbound"
            )
            expect(page.get_by_role("heading", name="欢迎回来")).to_be_visible()
            expect(page.locator(".brand-opening")).to_have_count(0)
            metrics = page.evaluate("""() => ({
              documentWidth: document.documentElement.scrollWidth,
              font: getComputedStyle(document.querySelector('#auth-email')).fontSize,
              button: document.querySelector('.primary-btn').getBoundingClientRect().height,
              surface: getComputedStyle(document.querySelector('.auth-window')).backgroundColor,
            })""")
            assert (
                metrics["documentWidth"] == width
                and metrics["button"] >= 44
                and not errors
            )
            if width in (1440, 390):
                page.screenshot(path=OUTPUT / f"login-{width}-{theme}.png")
            rows.append({"viewport": [width, height], "theme": theme, **metrics})
            page.close()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.add_init_script("""(() => {
      window.brandFrames = [];
      const collect = (t) => {
        const spark = document.querySelector('.opening-particles circle');
        const ribbon = document.querySelector('.ribbon-current');
        if (spark && ribbon) window.brandFrames.push([t, getComputedStyle(spark).transform,
          getComputedStyle(ribbon).strokeDashoffset]);
        requestAnimationFrame(collect);
      };
      requestAnimationFrame(collect);
    })()""")
    page.goto(ORIGIN + "/login", wait_until="domcontentloaded")
    expect(page.get_by_role("button", name="跳过动画")).to_be_focused()
    page.screenshot(path=OUTPUT / "opening-frame-1.png")
    page.wait_for_timeout(140)
    page.screenshot(path=OUTPUT / "opening-frame-2.png")
    page.wait_for_timeout(140)
    page.screenshot(path=OUTPUT / "opening-frame-3.png")
    page.keyboard.press("Escape")
    expect(page.locator(".brand-opening")).to_have_count(0)
    expect(page.locator("#main-content")).to_be_focused()
    frames = page.evaluate("window.brandFrames")
    assert len({frame[1] for frame in frames}) > 6
    assert len({frame[2] for frame in frames}) > 6
    page.reload(wait_until="domcontentloaded")
    expect(page.locator(".brand-opening")).to_have_count(0)
    page.locator("#auth-email").fill(
        os.environ.get("ADMIN_EMAIL", "unbound-admin@example.test")
    )
    page.locator("#auth-password").fill(os.environ["ADMIN_PASSWORD"])
    with page.expect_response(
        lambda response: "/api/v1/auth/login" in response.url
    ) as login:
        page.locator(".primary-btn").click()
    assert login.value.ok
    page.wait_for_url("**/admin")
    expect(page.locator(".admin-shell")).to_be_visible()
    deltas = [b[0] - a[0] for a, b in zip(frames, frames[1:])]
    report = {
        "browser": browser.version,
        "viewports": rows,
        "openingFrameCount": len(frames),
        "changedParticleTransforms": len({frame[1] for frame in frames}),
        "changedPathOffsets": len({frame[2] for frame in frames}),
        "rafMedianMs": round(statistics.median(deltas), 2),
        "rafMaxMs": round(max(deltas), 2),
        "rafOver25Ms": sum(delta > 25 for delta in deltas),
        "reducedMotion": "removed startup layer in all viewport runs",
        "keyboard": "Escape closed the dialog and focused main",
        "sessionReplay": False,
        "authenticatedRoute": "/admin",
    }
    (OUTPUT / "run.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    (OUTPUT / "motion-frames.json").write_text(json.dumps(frames, indent=2) + "\n")
    print(json.dumps({key: val for key, val in report.items() if key != "viewports"}))
