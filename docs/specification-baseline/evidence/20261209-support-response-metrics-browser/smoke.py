"""客服首次响应与解决时长驾驶舱浏览器验收。"""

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
    email = f"support-metrics-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "时长验收用户", "password": "Friend2028"},
        ah,
    )
    token = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})[
        "access_token"
    ]
    ticket = req(
        "POST",
        "/api/v1/support/tickets",
        {
            "category": "learning",
            "subject": f"响应时长验收 {suffix}",
            "description": "验证首次公开回复和解决时长进入驾驶舱。",
        },
        token,
    )
    assert ticket["first_response_at"] is None
    replied = req(
        "POST",
        f"/api/v1/admin/support/tickets/{ticket['ticket_no']}/messages",
        {"body": "已收到，正在核查。"},
        ah,
    )
    assert replied["first_response_at"]
    resolved = req(
        "PATCH",
        f"/api/v1/admin/support/tickets/{ticket['ticket_no']}",
        {"status": "resolved"},
        ah,
    )
    assert resolved["resolution_minutes"] is not None
    cockpit = req("GET", "/api/v1/admin/cockpit", None, ah)["queues"]["support"]
    assert cockpit["first_response_avg_minutes"] is not None
    assert cockpit["resolution_avg_minutes"] is not None
    result = {
        "ticket_no": ticket["ticket_no"],
        "first_response_minutes": replied["first_response_minutes"],
        "resolution_minutes": resolved["resolution_minutes"],
        "first_response_avg_minutes": cockpit["first_response_avg_minutes"],
        "resolution_avg_minutes": cockpit["resolution_avg_minutes"],
        "unresponded": cockpit["unresponded"],
    }

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 1000})
        page = await context.new_page()
        await login(page, ADMIN_EMAIL, ADMIN_PASSWORD)
        await page.goto(ORIGIN + "/admin/cockpit", wait_until="domcontentloaded")
        await page.wait_for_timeout(1300)
        body = await page.locator("body").inner_text()
        result["first_response_visible"] = "平均首响" in body
        result["resolution_visible"] = "平均解决" in body
        assert result["first_response_visible"] and result["resolution_visible"]
        await page.screenshot(path=str(HERE / "01-cockpit-support-metrics.png"), full_page=True)
        await browser.close()

    result["passed"] = True
    (HERE / "run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
