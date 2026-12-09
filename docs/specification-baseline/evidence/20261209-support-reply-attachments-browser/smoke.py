"""客服工单回复附件浏览器验收：用户回复附图→后台查看→后台回图→用户查看。"""

import asyncio
import json
import os
import time
from pathlib import Path

import requests
from PIL import Image
from playwright.async_api import async_playwright

API = os.environ.get("YANSHI_API", "http://127.0.0.1:8000")
ORIGIN = os.environ.get("YANSHI_WEB", "http://127.0.0.1:27341")
ADMIN_EMAIL = os.environ.get("YANSHI_ADMIN_EMAIL", "browser-admin@test.com")
ADMIN_PASSWORD = os.environ.get("YANSHI_ADMIN_PASSWORD", "")
HERE = Path(__file__).resolve().parent
USER_IMAGE = HERE / "user-reply.jpg"
ADMIN_IMAGE = HERE / "admin-reply.jpg"


def req(method, path, body=None, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = requests.request(method, API + path, json=body, headers=headers, timeout=20)
    response.raise_for_status()
    return response.json()["data"]


async def type_into(page, selector, value):
    field = page.locator(selector)
    await field.click()
    await field.type(value, delay=10)


async def login(page, email, password):
    await page.goto(ORIGIN + "/login", wait_until="domcontentloaded")
    await page.wait_for_timeout(900)
    tab = page.get_by_role("button", name="账号密码")
    if await tab.count():
        await tab.click()
    await page.wait_for_timeout(200)
    await type_into(page, "#auth-email", email)
    await type_into(page, "#auth-password", password)
    await page.locator(".primary-btn").click()
    await page.wait_for_timeout(1400)


async def rendered(page, selector):
    return await page.locator(selector).evaluate_all(
        "nodes => nodes.map(n => ({w: n.naturalWidth, h: n.naturalHeight, src: n.currentSrc || n.src}))"
    )


async def wait_images(page, count, timeout_ms=8000):
    for _ in range(timeout_ms // 250):
        data = await rendered(page, ".message-attachment")
        if len(data) == count and all(item["w"] > 0 for item in data):
            return data
        await page.wait_for_timeout(250)
    return await rendered(page, ".message-attachment")


async def main():
    if not ADMIN_PASSWORD:
        raise SystemExit("需要 YANSHI_ADMIN_PASSWORD")
    Image.new("RGB", (300, 220), (30, 120, 90)).save(USER_IMAGE, "JPEG", quality=90)
    Image.new("RGB", (260, 200), (180, 100, 20)).save(ADMIN_IMAGE, "JPEG", quality=90)
    suffix = str(int(time.time()))[-8:]
    email = f"support-reply-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "回复附件用户", "password": "Friend2028"},
        ah,
    )
    user = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})
    uh = user["access_token"]
    ticket = req(
        "POST",
        "/api/v1/support/tickets",
        {
            "category": "payment",
            "subject": "回复附件核对",
            "description": "先提交工单，再用回复补充截图。",
        },
        uh,
    )
    ticket_no = ticket["ticket_no"]
    result = {"user": email, "ticket_no": ticket_no}

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 1000})
        page = await context.new_page()
        await login(page, email, "Friend2028")
        await page.goto(ORIGIN + f"/support/{ticket_no}", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        await page.locator('input[type="file"]').set_input_files(str(USER_IMAGE))
        await page.wait_for_timeout(1600)
        await page.locator(".reply textarea").fill("这是补充的付款截图。")
        await page.locator(".reply button.primary").click()
        await page.wait_for_timeout(1800)
        user_thumbs = await wait_images(page, 1)
        result["user_reply_images"] = user_thumbs
        assert len(user_thumbs) == 1 and user_thumbs[0]["w"] > 0
        await page.screenshot(path=str(HERE / "01-user-reply-image.png"), full_page=True)

        admin_context = await browser.new_context(viewport={"width": 1366, "height": 1000})
        admin_page = await admin_context.new_page()
        await login(admin_page, ADMIN_EMAIL, ADMIN_PASSWORD)
        await admin_page.goto(ORIGIN + "/admin/support", wait_until="domcontentloaded")
        await admin_page.wait_for_timeout(1200)
        await admin_page.locator(".ticket-row").first.click()
        await admin_page.wait_for_timeout(1500)
        before = await wait_images(admin_page, 1)
        assert len(before) == 1 and before[0]["w"] > 0
        await admin_page.locator('input[type="file"]').set_input_files(str(ADMIN_IMAGE))
        await admin_page.wait_for_timeout(1600)
        await admin_page.locator(".reply textarea").fill("后台已收到，回传核对图。")
        await admin_page.locator(".reply button.primary").click()
        await admin_page.wait_for_timeout(1800)
        admin_thumbs = await wait_images(admin_page, 2)
        result["admin_reply_images"] = admin_thumbs
        assert len(admin_thumbs) == 2 and all(item["w"] > 0 for item in admin_thumbs)
        await admin_page.screenshot(
            path=str(HERE / "02-admin-reply-image.png"), full_page=True
        )

        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_timeout(1600)
        both = await wait_images(page, 2)
        result["user_sees_both_images"] = both
        result["user_url_after_reload"] = page.url
        result["user_body_excerpt_after_reload"] = (await page.locator("body").inner_text())[:500]
        await page.screenshot(path=str(HERE / "03-user-sees-both.png"), full_page=True)
        assert len(both) == 2 and all(item["w"] > 0 for item in both)
        await admin_context.close()
        await browser.close()

    result["passed"] = True
    (HERE / "run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
