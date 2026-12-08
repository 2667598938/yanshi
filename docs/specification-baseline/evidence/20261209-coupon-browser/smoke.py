"""折扣券人工订单浏览器验收：领取→选券→折后金额→履约核销。"""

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
    await page.wait_for_timeout(200)
    await type_into(page, "#auth-email", email)
    await type_into(page, "#auth-password", password)
    await page.locator(".primary-btn").click()
    await page.wait_for_timeout(1400)


async def main():
    if not ADMIN_PASSWORD:
        raise SystemExit("需要 YANSHI_ADMIN_PASSWORD")
    suffix = str(int(time.time()))[-8:]
    email = f"coupon-viewer-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req("PUT", "/api/v1/admin/commerce/config", {"payment_mode": "manual"}, ah)
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "折扣读者", "password": "Friend2028"},
        ah,
    )
    user = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})
    uh = user["access_token"]
    code = "coupon_browser_" + suffix
    campaign = req(
        "POST",
        "/api/v1/admin/marketing/campaigns",
        {
            "code": code,
            "activity_type": "membership_discount",
            "title": "浏览器折扣券",
            "audience": "all",
            "total_quota": 10,
            "per_user_limit": 1,
            "budget_cents": 10000,
            "unit_cost_cents": 100,
            "reward_type": "coupon",
            "reward_value": {
                "kind": "discount",
                "percent_off": 20,
                "max_discount_cents": 500,
                "min_amount_cents": 100,
            },
            "reward_valid_days": 30,
            "auto_approve": True,
            "placements": ["activity"],
            "config": {"condition": {}},
        },
        ah,
    )
    req(
        "POST",
        f"/api/v1/admin/marketing/campaigns/{campaign['id']}/status",
        {"status": "published"},
        ah,
    )
    claim = req(
        "POST",
        f"/api/v1/marketing/campaigns/{campaign['id']}/claim",
        {"idempotency_key": "coupon-browser-claim"},
        uh,
    )
    coupon = claim["coupon"]["code"]
    result = {"user": email, "coupon": coupon}

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 900})
        page = await context.new_page()
        await login(page, email, "Friend2028")
        await page.goto(ORIGIN + "/vip", wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)
        chip = page.locator(".coupon-chips button").first
        await chip.click()
        result["selected"] = await page.locator(".coupon-input-row input").input_value()
        assert result["selected"] == coupon
        await page.screenshot(path=str(HERE / "01-vip-coupon.png"), full_page=True)

        await page.locator(".buy-btn").first.click()
        await page.wait_for_timeout(1200)
        result["order_url"] = page.url
        body = await page.locator("body").inner_text()
        result["discounted_amount_visible"] = "15.20" in body
        result["discount_detail_visible"] = "折扣券" in body and "3.80" in body
        assert result["discounted_amount_visible"] and result["discount_detail_visible"]
        await page.screenshot(path=str(HERE / "02-order-discount.png"), full_page=True)

        order_no = page.url.rstrip("/").split("/")[-1]
        result["order_no"] = order_no
        req(
            "POST",
            f"/api/v1/admin/commerce/manual-orders/{order_no}/transition",
            {"action": "confirm", "note": "浏览器验收确认收款"},
            ah,
        )
        req(
            "POST",
            f"/api/v1/admin/commerce/manual-orders/{order_no}/transition",
            {"action": "fulfill", "note": ""},
            ah,
        )
        coupons = req("GET", "/api/v1/marketing/coupons", None, uh)
        result["coupon_used"] = next(item for item in coupons if item["code"] == coupon)["status"]
        assert result["coupon_used"] == "used"
        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_timeout(1000)
        fulfilled = await page.locator("body").inner_text()
        result["fulfilled_visible"] = "已履约" in fulfilled
        assert result["fulfilled_visible"]
        await page.screenshot(path=str(HERE / "03-order-fulfilled.png"), full_page=True)
        await browser.close()

    result["passed"] = True
    (HERE / "run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
