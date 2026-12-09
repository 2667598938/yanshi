"""客服满意度浏览器验收：解决工单→用户评价→后台与驾驶舱展示。"""

import asyncio
import json
import os
import time
from pathlib import Path

import requests
from playwright.async_api import async_playwright

API = os.environ.get("YANSHI_API", "http://127.0.0.1:8000")
ORIGIN = os.environ.get("YANSHI_WEB", "http://127.0.0.1:27341")
ADMIN_EMAIL = os.environ.get("YANSHI_ADMIN_EMAIL", "browser-admin@test.com")
ADMIN_PASSWORD = os.environ.get("YANSHI_ADMIN_PASSWORD", "")
HERE = Path(__file__).resolve().parent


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
        await page.wait_for_timeout(250)
    await type_into(page, "#auth-email", email)
    await type_into(page, "#auth-password", password)
    await page.locator(".primary-btn").click()
    await page.wait_for_timeout(1400)


async def main():
    if not ADMIN_PASSWORD:
        raise SystemExit("需要 YANSHI_ADMIN_PASSWORD")
    suffix = str(int(time.time()))[-8:]
    email = f"support-rating-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "评价用户", "password": "Friend2028"},
        ah,
    )
    user = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})
    uh = user["access_token"]
    ticket = req(
        "POST",
        "/api/v1/support/tickets",
        {
            "category": "learning",
            "subject": "满意度验收工单",
            "description": "请处理后在用户端提交服务评价。",
        },
        uh,
    )
    ticket_no = ticket["ticket_no"]
    req(
        "PATCH",
        f"/api/v1/admin/support/tickets/{ticket_no}",
        {"status": "resolved", "priority": "normal"},
        ah,
    )
    result = {"user": email, "ticket_no": ticket_no}

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 1000})
        page = await context.new_page()
        await login(page, email, "Friend2028")
        await page.goto(ORIGIN + f"/support/{ticket_no}", wait_until="domcontentloaded")
        await page.wait_for_timeout(1400)
        result["rating_form_visible"] = await page.locator(".rating-form").count()
        assert result["rating_form_visible"] == 1
        await page.locator(".rating-picker button").nth(4).click()
        await page.locator(".rating-form textarea").fill("响应很快，说明清楚。")
        await page.screenshot(path=str(HERE / "01-user-rating-form.png"), full_page=True)
        await page.locator(".rating-form button.primary").click()
        await page.wait_for_timeout(1400)
        scored = await page.locator(".rating-done").inner_text()
        result["user_rating_text"] = scored
        assert "5.0" in scored and "响应很快，说明清楚。" in scored
        await page.screenshot(path=str(HERE / "02-user-rated.png"), full_page=True)

        admin_context = await browser.new_context(viewport={"width": 1366, "height": 1000})
        admin_page = await admin_context.new_page()
        await login(admin_page, ADMIN_EMAIL, ADMIN_PASSWORD)
        await admin_page.goto(ORIGIN + "/admin/support", wait_until="domcontentloaded")
        await admin_page.wait_for_timeout(1200)
        await admin_page.locator(".ticket-row").first.click()
        await admin_page.wait_for_timeout(1200)
        admin_rating = await admin_page.locator(".rating-summary").inner_text()
        result["admin_rating_text"] = admin_rating
        assert "5.0" in admin_rating and "响应很快" in admin_rating
        await admin_page.screenshot(path=str(HERE / "03-admin-rating.png"), full_page=True)

        await admin_page.goto(ORIGIN + "/admin/cockpit", wait_until="domcontentloaded")
        await admin_page.wait_for_timeout(1400)
        cockpit = await admin_page.locator("body").inner_text()
        result["cockpit_shows_rating"] = "满意度 5.0" in cockpit
        assert result["cockpit_shows_rating"]
        await admin_page.screenshot(path=str(HERE / "04-cockpit-rating.png"), full_page=True)
        await admin_context.close()
        await browser.close()

    result["passed"] = True
    (HERE / "run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
