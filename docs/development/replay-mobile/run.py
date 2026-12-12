"""Measure the candidate review tabs and help example in headless Chromium."""

import argparse
import base64
import json
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ORIGIN = "http://127.0.0.1:19781"
LABELS = ["学习统计", "任务计划", "错题本", "挖空背诵", "真题套卷", "二刷重测"]


def run(executable, observe):
    bundle = json.loads(subprocess.check_output(["node", "replay-mobile/build.mjs"], cwd=ROOT))
    html = f"""<!doctype html><meta charset="utf-8">
        <link rel="stylesheet" href="/{bundle['style']}">
        <div id="workspace"></div><div id="help"></div>
        <script type="module" src="/{bundle['entry']}"></script>"""
    types = {".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2", ".woff": "font/woff"}

    def serve(route):
        url = route.request.url
        path = url.removeprefix(ORIGIN)
        if url == ORIGIN + "/":
            route.fulfill(content_type="text/html; charset=utf-8", body=html)
        elif url.startswith(ORIGIN + "/") and path in bundle["files"]:
            mime = types.get(Path(path).suffix, "application/octet-stream")
            route.fulfill(content_type=mime, body=base64.b64decode(bundle["files"][path]))
        else:
            route.abort()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable)
        print("Chromium", browser.version)
        page = browser.new_page(service_workers="block")
        page.route("**/*", serve)
        page.on("pageerror", lambda error: print(error))
        page.set_default_timeout(5000)
        page.goto(ORIGIN)
        tabs = page.locator(".workspace-tabs a")
        tabs.first.wait_for()
        search = page.get_by_label("搜索帮助文章")
        search.fill("会员")
        assert tabs.all_text_contents() == LABELS
        differences = []
        for width in (247, 248, 320, 375, 430, 685, 686, 1024):
            page.set_viewport_size({"width": width, "height": 900})
            page.evaluate("async () => { await document.fonts.ready }")
            result = page.evaluate("""() => {
              const nav = document.querySelector('.workspace-tabs')
              const rows = new Set([...nav.children].map(a => a.offsetTop))
              const field = document.querySelector('.search input')
              const hint = document.getElementById(field.getAttribute('aria-describedby'))
              return {
                rows: rows.size,
                wrapped: [...nav.children].filter(a => {
                  const range = document.createRange()
                  range.selectNodeContents(a)
                  return new Set([...range.getClientRects()].map(r => r.top)).size !== 1
                }).length,
                pageOverflow: document.documentElement.scrollWidth > innerWidth,
                overflow: nav.scrollWidth > nav.clientWidth ||
                  [...nav.children].some(a => a.scrollWidth > a.clientWidth || a.scrollHeight > a.clientHeight),
                example: !!hint && hint.getBoundingClientRect().height > 0 &&
                  hint.scrollWidth <= hint.clientWidth && field.value === '会员' &&
                  hint.textContent.includes('人工订单、Token、退款')
              }
            }""")
            print(width, result)
            expected = 3 if width < 248 else 2 if width < 686 else 1
            if result != dict(rows=expected, wrapped=0, pageOverflow=False, overflow=False, example=True):
                differences.append(width)
        page.set_viewport_size({"width": 375, "height": 900})
        tabs.first.focus()
        for label in LABELS:
            assert page.evaluate("document.activeElement.textContent.trim()") == label
            page.keyboard.press("Tab")
        tabs.nth(2).click()
        assert page.locator(".workspace-tabs [aria-current=page]").inner_text() == LABELS[2]
        print("Keyboard order and active tab passed")
        browser.close()
        print("Widths different from stage 10:", differences)
        if differences and not observe:
            raise SystemExit(3)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium")
    parser.add_argument("--observe", action="store_true", help="report older layout differences without exit 3")
    args = parser.parse_args()
    run(args.chromium, args.observe)
