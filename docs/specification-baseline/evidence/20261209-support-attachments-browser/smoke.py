"""客服工单附件浏览器验收：用户上传截图→提交工单→用户与后台鉴权展示。"""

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
IMAGE = HERE / "proof.jpg"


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


async def rendered_image(page, selector):
    return await page.locator(selector).evaluate_all(
        "nodes => nodes.map(n => ({src: n.currentSrc || n.src, w: n.naturalWidth, h: n.naturalHeight}))"
    )


async def main():
    if not ADMIN_PASSWORD:
        raise SystemExit("需要 YANSHI_ADMIN_PASSWORD")
    Image.new("RGB", (320, 240), (20, 110, 160)).save(IMAGE, "JPEG", quality=90)
    suffix = str(int(time.time()))[-8:]
    email = f"support-proof-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "附件工单用户", "password": "Friend2028"},
        ah,
    )
    result = {"user": email}

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 1000})
        page = await context.new_page()
        await login(page, email, "Friend2028")
        await page.goto(ORIGIN + "/support", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        await page.locator("select").first.select_option("payment")
        await type_into(page, 'input[placeholder="问题标题"]', "人工付款截图核对")
        await type_into(
            page,
            "textarea[placeholder*='请描述发生了什么']",
            "附件是人工付款截图，请核对订单与金额。",
        )
        await page.locator('input[type="file"]').set_input_files(str(IMAGE))
        await page.wait_for_timeout(1800)
        result["pending_thumbnail_count"] = await page.locator(
            ".attachment-preview img"
        ).count()
        assert result["pending_thumbnail_count"] == 1
        await page.locator("button.primary", has_text="提交工单").click()
        await page.wait_for_timeout(1800)
        result["ticket_url"] = page.url
        result["ticket_no"] = page.url.rstrip("/").split("/")[-1]
        thumbs = await rendered_image(page, ".attachment-thumb")
        result["user_thumbnails"] = thumbs
        assert len(thumbs) == 1 and thumbs[0]["w"] > 0 and thumbs[0]["h"] > 0
        assert "人工付款截图核对" in await page.locator("body").inner_text()
        await page.screenshot(path=str(HERE / "01-user-ticket-attachment.png"), full_page=True)

        admin_context = await browser.new_context(viewport={"width": 1366, "height": 1000})
        admin_page = await admin_context.new_page()
        await login(admin_page, ADMIN_EMAIL, ADMIN_PASSWORD)
        await admin_page.goto(ORIGIN + "/admin/support", wait_until="domcontentloaded")
        await admin_page.wait_for_timeout(1200)
        await admin_page.locator(".ticket-row").first.click()
        await admin_page.wait_for_timeout(1500)
        admin_thumbs = await rendered_image(admin_page, ".attachment-thumb")
        result["admin_thumbnails"] = admin_thumbs
        assert len(admin_thumbs) == 1 and admin_thumbs[0]["w"] > 0
        assert result["ticket_no"] in await admin_page.locator("body").inner_text()
        await admin_page.screenshot(
            path=str(HERE / "02-admin-ticket-attachment.png"), full_page=True
        )
        await admin_context.close()
        await browser.close()

    result["passed"] = True
    (HERE / "run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
