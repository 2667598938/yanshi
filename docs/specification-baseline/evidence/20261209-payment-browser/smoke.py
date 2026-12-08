"""在线支付适配器关闭态真实 Chromium 验收：后台开关、用户入口与回调 503。"""

import asyncio
import hashlib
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
    return response


def ok(method, path, body=None, token=None):
    response = req(method, path, body, token)
    response.raise_for_status()
    return response.json()["data"]


async def type_into(page, selector, value):
    field = page.locator(selector)
    await field.click()
    await field.type(value, delay=10)


async def login(page, email, password):
    await page.goto(ORIGIN + "/login", wait_until="domcontentloaded")
    await page.wait_for_timeout(800)
    tab = page.get_by_role("button", name="账号密码")
    if await tab.count():
        await tab.click()
    await page.wait_for_timeout(200)
    await type_into(page, "#auth-email", email)
    await type_into(page, "#auth-password", password)
    await page.locator(".primary-btn").click()
    await page.wait_for_timeout(1200)


async def main():
    if not ADMIN_PASSWORD:
        raise SystemExit("需要 YANSHI_ADMIN_PASSWORD")
    suffix = str(int(time.time()))[-8:]
    email = f"payment-viewer-{suffix}@test.com"
    admin = ok("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    ok(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "支付读者", "password": "Friend2028"},
        ah,
    )
    result = {"user": email}
    try:
        config = ok("GET", "/api/v1/admin/commerce/config", None, ah)
        assert config["online_enabled"] is False
        assert config["wechat_configured"] is False
        assert config["alipay_configured"] is False
        ok("PUT", "/api/v1/admin/commerce/config", {"payment_mode": "wechat"}, ah)
        products = ok("GET", "/api/v1/commerce/products")
        assert products["payment_mode"] == "wechat"
        assert products["purchasable"] is False
        callback = req(
            "POST",
            "/api/v1/commerce/webhooks/wechat",
            body=None,
            token=None,
        )
        result["webhook_status"] = callback.status_code
        result["webhook_body"] = callback.json()
        assert callback.status_code == 503

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
            )
            context = await browser.new_context(viewport={"width": 1366, "height": 900})
            page = await context.new_page()
            await login(page, ADMIN_EMAIL, ADMIN_PASSWORD)
            await page.goto(ORIGIN + "/admin/commerce", wait_until="domcontentloaded")
            await page.wait_for_timeout(1800)
            body_text = await page.locator("body").inner_text()
            result["admin_online_closed"] = "在线总开关" in body_text and "关闭中" in body_text
            result["admin_mode_wechat"] = await page.locator("select").first.input_value() == "wechat"
            assert result["admin_online_closed"] is True
            assert result["admin_mode_wechat"] is True
            await page.screenshot(path=str(HERE / "01-admin-payment-mode.png"), full_page=True)

            user_page = await context.new_page()
            await login(user_page, email, "Friend2028")
            await user_page.goto(ORIGIN + "/vip", wait_until="domcontentloaded")
            await user_page.wait_for_timeout(1500)
            user_text = await user_page.locator("body").inner_text()
            result["vip_closed_visible"] = "暂未开放" in user_text
            result["vip_buy_buttons"] = await user_page.locator(".buy-btn").count()
            assert result["vip_closed_visible"] is True
            assert result["vip_buy_buttons"] == 0
            await user_page.screenshot(path=str(HERE / "02-user-payment-closed.png"), full_page=True)
            await browser.close()
    finally:
        ok("PUT", "/api/v1/admin/commerce/config", {"payment_mode": "manual"}, ah)
        result["reset_mode"] = "manual"

    result["passed"] = True
    (HERE / "run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
