"""客服分配浏览器验收：未分配筛选→客服回复自动认领→我的工单。"""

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
    email = f"support-assign-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    members = req("GET", "/api/v1/admin/members", None, ah)
    admin_id = next(item["id"] for item in members if item["email"] == ADMIN_EMAIL)
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "分配验收用户", "password": "Friend2028"},
        ah,
    )
    user = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})
    ticket = req(
        "POST",
        "/api/v1/support/tickets",
        {
            "category": "payment",
            "subject": f"分配筛选验收 {suffix}",
            "description": "这张工单应先出现在未分配，再由客服回复自动认领。",
        },
        user["access_token"],
    )
    ticket_no = ticket["ticket_no"]
    result = {"ticket_no": ticket_no, "admin_id": admin_id, "subject": ticket["subject"]}

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 1000})
        page = await context.new_page()
        await login(page, ADMIN_EMAIL, ADMIN_PASSWORD)
        await page.goto(ORIGIN + "/admin/support", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        await page.locator(".filter select").nth(1).select_option("unassigned")
        await page.wait_for_timeout(1000)
        row = page.locator(".ticket-row", has_text=ticket_no)
        result["visible_unassigned"] = await row.count()
        assert result["visible_unassigned"] == 1
        await row.click()
        await page.wait_for_timeout(1000)
        before = await page.locator(".controls select").nth(2).input_value()
        result["assignee_before"] = before
        assert before == "0"
        await page.locator(".reply textarea").fill("我来处理这张工单。")
        await page.locator(".reply button.primary").click()
        await page.wait_for_timeout(1600)
        after = await page.locator(".controls select").nth(2).input_value()
        result["assignee_after"] = after
        assert after == str(admin_id)
        await page.screenshot(path=str(HERE / "01-auto-assigned.png"), full_page=True)

        await page.get_by_text("← 返回工单列表").click()
        await page.wait_for_timeout(900)
        await page.locator(".filter select").nth(1).select_option("me")
        await page.wait_for_timeout(1000)
        mine = page.locator(".ticket-row", has_text=ticket_no)
        result["visible_in_mine"] = await mine.count()
        assert result["visible_in_mine"] == 1
        await page.screenshot(path=str(HERE / "02-my-tickets.png"), full_page=True)
        await context.close()
        await browser.close()

    result["passed"] = True
    (HERE / "run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
