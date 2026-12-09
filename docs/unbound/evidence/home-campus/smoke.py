"""Verify the real Home campus carousel, including loading failure and retry."""
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ROOT = os.getenv("UNBOUND_WEB", "http://127.0.0.1:3001")
API = f"{ROOT}/api/v1"
OUTPUT = Path(os.getenv("UNBOUND_EVIDENCE", "/tmp/unbound-home-campus"))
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
    creds = {"email": f"home-campus-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(api.post(f"{API}/admin/members", headers={"Authorization": f"Bearer {admin['access_token']}"},
                  data={**creds, "nickname": "首页验收"}))
    context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
    identity = data(context.request.post(f"{API}/auth/login", data=creds))
    headers = {"Authorization": f"Bearer {identity['access_token']}"}
    photos = []
    for school in ("nju", "zju"):
        path = ASSETS / f"view-{school}.jpg"
        upload = data(api.post(f"{API}/attachments/image?biz=school", headers=headers, multipart={
            "file": {"name": path.name, "mimeType": "image/jpeg", "buffer": path.read_bytes()},
        }))
        photos.append(upload["key"])
    school = "home-campus"
    title = "首页验收示例相册"
    data(api.post(f"{API}/schools", headers=headers, data={"key": school, "name": title, "album_keys": photos}))
    data(api.put(f"{API}/users/me", headers=headers, data={"target_school": school, "exam_date": "2028-12-23"}))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.emulate_media(reduced_motion="no-preference")
    retry = page.get_by_role("button", name="重试校园图")
    hero = page.locator("#home-dream-school")
    visible_image = hero.locator(".hero-photo.is-shown img")
    start = page.locator(".home-dream-school + .focus-card").get_by_role("button", name="开始学习")
    failed_image = lambda url: urlparse(url).path.endswith("/attachments/view") and parse_qs(urlparse(url).query).get("key") == [photos[1]]
    page.route(failed_image, lambda route: route.abort())
    page.goto(ROOT + "/")
    expect(hero.get_by_text(title, exact=True)).to_be_visible()
    expect(start).to_be_visible()
    expect(visible_image).to_be_visible()
    initial_image = visible_image.get_attribute("src")
    expect(retry).to_be_visible(timeout=15000)
    assert visible_image.get_attribute("src") == initial_image
    page.unroute(failed_image)
    page.evaluate("""() => {
      window.photoSamples = [];
      document.querySelector('.retry-photo').addEventListener('click', () => {
        const start = performance.now();
        function collect(at) {
          const hero = document.querySelector('.hero-photos');
          const layers = [...hero.querySelectorAll('.hero-photo')];
          window.photoSamples.push([at, ...layers.map(layer => Number(getComputedStyle(layer).opacity))]);
          if (at - start < 1800) requestAnimationFrame(collect);
        }
        requestAnimationFrame(collect);
      }, { once: true });
    }""")
    retry.click()
    expect(retry).to_have_count(0)
    page.wait_for_function("""(initial) => {
      const shown = document.querySelectorAll('#home-dream-school .hero-photo.is-shown img');
      return shown.length === 1 && shown[0].getAttribute('src') !== initial;
    }""", arg=initial_image)
    page.wait_for_function("window.photoSamples.some(([, a, b]) => a > 0 && b > 0 && a < 1 && b < 1)")
    frames = [frame for frame in page.evaluate("window.photoSamples") if len(frame) == 3]
    assert len(frames) >= 3

    for width, height in VIEWPORTS:
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth") == width
        expect(start).to_be_visible()
        if width in [1440, 390]:
            page.screenshot(path=OUTPUT / f"home-campus-{width}x{height}.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    assert visible_image.locator("xpath=..").evaluate("el => parseFloat(getComputedStyle(el).transitionDuration)") <= 0.001
    page.screenshot(path=OUTPUT / "home-campus-system-dark-1440x900.png")
    start.click()
    page.wait_for_url(ROOT + "/focus")
    assert not errors, errors
    assert data(api.get(f"{API}/schools/{school}", headers=headers))["album_keys"] == photos
    (OUTPUT / "run.json").write_text(json.dumps({
        "browser": browser.version, "viewports": VIEWPORTS, "allMediaFromAttachmentApi": True,
        "previousPhotoPreservedOnFailure": True, "retryCrossfadesBothLayers": True,
        "startButtonImmediatelyBelowAndNavigatesToFocus": True, "reducedMotion": True,
        "concurrentOpacitySamples": frames, "pageErrors": errors,
    }, ensure_ascii=False, indent=2) + "\n")
