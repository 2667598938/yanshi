"""实时公告与消息真实 Chromium 验收：SSE 推送后页面不刷新更新。"""

import asyncio
import json
import os
import time

import requests
from playwright.async_api import async_playwright

API = os.environ.get("YANSHI_API", "http://127.0.0.1:8000")
ORIGIN = os.environ.get("YANSHI_WEB", "http://127.0.0.1:27341")
ADMIN_EMAIL = os.environ.get("YANSHI_ADMIN_EMAIL", "browser-admin@test.com")
ADMIN_PASSWORD = os.environ.get("YANSHI_ADMIN_PASSWORD", "")


def req(method, path, body=None, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    r = requests.request(method, API + path, json=body, headers=headers, timeout=20)
    r.raise_for_status()
    return r.json()["data"]


async def type_into(page, selector, value):
    field = page.locator(selector)
    await field.click()
    await field.type(value, delay=10)


async def login(page, email, password):
    await page.goto(ORIGIN + "/login", wait_until="domcontentloaded")
    await page.wait_for_timeout(1000)
    tab = page.get_by_role("button", name="账号密码")
    if await tab.count():
        await tab.click()
    await page.wait_for_timeout(250)
    await type_into(page, "#auth-email", email)
    await type_into(page, "#auth-password", password)
    await page.locator(".primary-btn").click()
    await page.wait_for_timeout(1500)


def publish_notice(ah, suffix, order):
    notice = req(
        "POST",
        "/api/v1/admin/notices",
        {
            "title": f"实时公告 {order} {suffix}",
            "content": "这条公告由 SSE 在页面打开期间推送，不刷新页面。",
            "audience": "all",
            "placements": ["home", "message"],
            "priority": 999 - order,
        },
        ah,
    )
    req("POST", f"/api/v1/admin/notices/{notice['id']}/publish", None, ah)
    return notice


async def main():
    if not ADMIN_PASSWORD:
        raise SystemExit("需要 YANSHI_ADMIN_PASSWORD")
    suffix = str(int(time.time()))[-8:]
    email = f"realtime-viewer-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "实时读者", "password": "Friend2028"},
        ah,
    )
    result = {"user": email}
    shot_dir = os.path.dirname(os.path.abspath(__file__))

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 900})
        page = await context.new_page()
        errors, failed, auth_probes, rate_probes = [], [], [], []
        page.on(
            "console",
            lambda m: auth_probes.append(m.text)
            if m.type == "error" and "401" in m.text
            else (
                rate_probes.append(m.text)
                if m.type == "error" and "429" in m.text
                else (errors.append(m.text) if m.type == "error" else None)
            ),
        )
        page.on(
            "response",
            lambda r: auth_probes.append(f"{r.status} {r.url}")
            if r.status == 401 and "/auth/" in r.url
            else (
                rate_probes.append(f"{r.status} {r.url}")
                if r.status == 429 and "/group/presence" in r.url
                else (failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            ),
        )
        await login(page, email, "Friend2028")
        await page.goto(ORIGIN + "/", wait_until="domcontentloaded")
        await page.wait_for_function(
            "document.querySelector('.app-shell')?.dataset.live === 'sse'", timeout=10000
        )
        result["sse_connected"] = True

        first = publish_notice(ah, suffix, 1)
        await page.locator(".notice-stack").get_by_text(first["title"]).wait_for(timeout=10000)
        result["home_notice_without_reload"] = True
        await page.screenshot(path=os.path.join(shot_dir, "01-home-sse-notice.png"), full_page=True)

        await page.goto(ORIGIN + "/messages", wait_until="domcontentloaded")
        await page.wait_for_timeout(500)
        assert await page.locator(".msg-row").get_by_text(first["title"]).count() >= 1
        result["message_list_initial"] = True

        second = publish_notice(ah, suffix, 2)
        await page.locator(".msg-row").get_by_text(second["title"]).wait_for(timeout=10000)
        assert await page.locator(".app-shell").get_attribute("data-live") == "sse"
        result["message_list_without_reload"] = True
        await page.screenshot(path=os.path.join(shot_dir, "02-messages-sse.png"), full_page=True)
        await browser.close()

    result["console_errors"] = errors
    result["failed_responses"] = failed
    result["expected_auth_probes"] = auth_probes
    result["expected_rate_limits"] = rate_probes
    assert not errors, errors
    assert not failed, failed
    assert all(
        "/group/presence" in item for item in rate_probes if item.startswith("429 ")
    ), rate_probes
    with open(os.path.join(shot_dir, "run.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


asyncio.run(main())
