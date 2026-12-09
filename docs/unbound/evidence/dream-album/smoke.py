"""Verify campus photos using real attachment and school data in Chromium."""
import json
import os
from pathlib import Path
from uuid import uuid4
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = os.getenv("UNBOUND_WEB", "http://127.0.0.1:3001")
API = f"{ROOT}/api/v1"
OUTPUT = Path(os.getenv("UNBOUND_EVIDENCE", "/tmp/unbound-dream-album"))
OUTPUT.mkdir(parents=True, exist_ok=True)
ASSETS = Path(__file__).resolve().parents[4] / "web/src/assets/schools"
VIEWPORTS = [(1920, 1080), (1440, 900), (1280, 800), (1024, 768), (768, 1024), (390, 844), (360, 800)]


def data(response):
    assert response.ok, (response.url, response.status)
    return response.json()["data"]


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    api = playwright.request.new_context()
    admin = data(api.post(f"{API}/auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    creds = {"email": f"album-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(api.post(f"{API}/admin/members", headers={"Authorization": f"Bearer {admin['access_token']}"},
                  data={**creds, "nickname": "相册验收"}))
    context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light", has_touch=True)
    identity = data(context.request.post(f"{API}/auth/login", data=creds))
    headers = {"Authorization": f"Bearer {identity['access_token']}"}
    photos = []
    for path in [ASSETS / f"view-{school}.jpg" for school in ("pku", "zju", "nju")]:
        upload = data(api.post(f"{API}/attachments/image?biz=school", headers=headers, multipart={
            "file": {"name": path.name, "mimeType": "image/jpeg", "buffer": path.read_bytes()},
        }))
        photos.append(upload["key"])
    school = "campus-preview"
    title = "浏览器验收示例相册"
    data(api.post(f"{API}/schools", headers=headers, data={
        "key": school, "name": title, "album_keys": photos,
        "info": {"description": "隔离验收目录，使用仓库内已有校园照片测试真实附件读写。", "city": "验收环境"},
    }))
    page = context.new_page()
    errors = []
    responses = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda response: responses.append(response.status)
            if "/attachments/view?" in response.url else None)
    page.goto(ROOT + "/dream-wall")
    card = page.get_by_role("button", name=title, exact=False)
    album = page.get_by_role("dialog", name=title)
    close = album.get_by_role("button", name="关闭相册")
    full = album.get_by_role("button", name="全屏查看")
    stage = album.locator(".campus-stage")
    card.click()
    expect(close).to_be_focused()
    expect(full).to_be_enabled()
    close.press("ArrowRight")
    expect(album.get_by_text("2 / 3")).to_be_visible()
    close.press("ArrowLeft")
    expect(album.get_by_text("1 / 3")).to_be_visible()
    expect(full).to_be_enabled()

    page.evaluate("""() => {
      window.albumFrames = [];
      document.querySelector('[aria-label="全屏查看"]').addEventListener('click', () => {
        const start = performance.now();
        const stage = document.querySelector('.campus-stage');
        function collect(at) {
          window.albumFrames.push([at, stage.getBoundingClientRect().width]);
          if (at - start < 390) requestAnimationFrame(collect);
        }
        requestAnimationFrame(collect);
      }, { once: true });
    }""")
    full.focus()
    full.press("Enter")
    expect(album).to_have_class("campus-album is-full")
    page.wait_for_function("new Set(window.albumFrames.map(frame => frame[1])).size >= 4")
    frames = page.evaluate("window.albumFrames")
    album.get_by_role("button", name="放大照片").click()
    expect(album.get_by_text("2×")).to_be_visible()
    box = stage.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] / 2 + 100, box["y"] + box["height"] / 2 + 40, steps=5)
    page.mouse.up()
    assert "100px" in stage.locator("img").evaluate("img => img.style.transform")
    album.get_by_role("button", name="退出全屏").press("Escape")
    expect(album).to_have_class("campus-album")
    expect(full).to_be_enabled()

    for width, height in VIEWPORTS:
        page.set_viewport_size({"width": width, "height": height})
        bbox = album.bounding_box()
        assert 0 <= bbox["x"] <= bbox["x"] + bbox["width"] <= width
        assert page.evaluate("document.documentElement.scrollWidth") == width
        if width in [1440, 390]:
            page.screenshot(path=OUTPUT / f"album-light-{width}x{height}.png")

    page.set_viewport_size({"width": 390, "height": 844})
    stage = album.locator(".campus-stage")
    box = stage.bounding_box()
    cdp = context.new_cdp_session(page)
    start_x = box["x"] + box["width"] * 0.75
    start_y = box["y"] + box["height"] / 2
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": start_x, "y": start_y}]})
    for x in (start_x - 25, start_x - 55, start_x - 105):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": start_y}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    expect(album.get_by_text("2 / 3")).to_be_visible()

    page.set_viewport_size({"width": 1440, "height": 900})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    expect(full).to_be_enabled()
    assert album.evaluate("el => getComputedStyle(el).colorScheme") == "dark"
    page.screenshot(path=OUTPUT / "album-dark-1440x900.png")
    full.press("Enter")
    expect(album).to_have_class("campus-album is-full")
    page.wait_for_function("document.querySelector('.campus-stage').getAnimations().length === 0")
    album.get_by_role("button", name="退出全屏").press("Escape")
    expect(full).to_be_enabled()
    failed_image = lambda url: urlparse(url).path.endswith("/attachments/view") and parse_qs(urlparse(url).query).get("key") == [photos[2]]
    page.route(failed_image, lambda route: route.abort())
    album.get_by_role("button", name="下一张照片").click()
    expect(album.get_by_text("照片暂时无法读取")).to_be_visible()
    page.unroute(failed_image)
    album.get_by_role("button", name="重试").click()
    expect(full).to_be_enabled()
    expect(album.get_by_text("3 / 3")).to_be_visible()
    close.press("Escape")
    expect(card).to_be_focused()
    expect(album).to_have_count(0)

    assert responses and all(status == 200 for status in responses)
    assert data(api.get(f"{API}/schools/{school}", headers=headers))["album_keys"] == photos
    assert not errors, errors
    (OUTPUT / "run.json").write_text(json.dumps({
        "browser": browser.version, "viewports": VIEWPORTS, "imageReads": len(responses),
        "albumOrderPreserved": True, "failedImageRecovery": True, "zoomAndPan": True, "touchSwipe": True,
        "reducedMotion": "passed", "keyboardAndFocusReturn": True,
        "sharedStageFrames": frames, "pageErrors": errors,
    }, ensure_ascii=False, indent=2) + "\n")
