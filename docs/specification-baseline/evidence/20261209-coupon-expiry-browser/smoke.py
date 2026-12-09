"""折扣券锁超时释放与用户端展示浏览器验收。"""

import asyncio
import json
import os
import sqlite3
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import requests
from playwright.async_api import async_playwright

API = os.environ.get("YANSHI_API", "http://127.0.0.1:8000")
ORIGIN = os.environ.get("YANSHI_WEB", "http://127.0.0.1:27341")
ADMIN_EMAIL = os.environ.get("YANSHI_ADMIN_EMAIL", "browser-admin@test.com")
ADMIN_PASSWORD = os.environ.get("YANSHI_ADMIN_PASSWORD", "")
HERE = Path(__file__).resolve().parent
DB = HERE.parents[3] / "server" / "data" / "dev.sqlite"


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


def expire_lock(code):
    past = (datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=5)).strftime(
        "%Y-%m-%d %H:%M:%S.%f"
    )
    with sqlite3.connect(DB) as db:
        db.execute("UPDATE marketing_coupons SET locked_until=? WHERE code=?", (past, code))
        db.commit()


async def main():
    if not ADMIN_PASSWORD:
        raise SystemExit("需要 YANSHI_ADMIN_PASSWORD")
    suffix = str(int(time.time()))[-8:]
    email = f"coupon-expiry-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "折扣券用户", "password": "Friend2028"},
        ah,
    )
    uh = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})[
        "access_token"
    ]
    req(
        "PUT",
        "/api/v1/admin/commerce/config",
        {"payment_mode": "manual"},
        ah,
    )
    campaign = req(
        "POST",
        "/api/v1/admin/marketing/campaigns",
        {
            "code": f"coupon_expiry_{suffix}",
            "activity_type": "membership_discount",
            "title": "折扣券超时释放验收",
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
    claimed = req(
        "POST",
        f"/api/v1/marketing/campaigns/{campaign['id']}/claim",
        {"idempotency_key": f"coupon-expiry-claim-{suffix}"},
        uh,
    )
    code = claimed["coupon"]["code"]
    assert claimed["status"] == "granted"
    first_order = req(
        "POST",
        "/api/v1/commerce/manual-orders",
        {
            "sku": "vip_monthly",
            "idempotency_key": f"coupon-expiry-order-{suffix}",
            "coupon_code": code,
        },
        uh,
    )
    coupon = next(
        item for item in req("GET", "/api/v1/marketing/coupons", None, uh) if item["code"] == code
    )
    assert coupon["status"] == "locked", coupon
    expire_lock(code)
    result = {
        "user": email,
        "coupon_code": code,
        "first_order_no": first_order["order_no"],
    }

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1100, "height": 900})
        page = await context.new_page()
        await login(page, email, "Friend2028")
        await page.goto(ORIGIN + "/activities", wait_until="domcontentloaded")
        await page.wait_for_timeout(1300)
        body = await page.locator("body").inner_text()
        result["coupon_visible"] = code in body
        result["discount_label"] = "20% 折扣券 · 下单时填写代码抵扣" in body
        result["redeem_hidden"] = "下单抵扣" in body
        card = page.locator(".coupon", has_text=code).first
        result["card_button_count"] = await card.locator("button").count()
        assert result["coupon_visible"] and result["discount_label"] and result["redeem_hidden"]
        assert result["card_button_count"] == 0
        await page.screenshot(path=str(HERE / "01-coupon-expired-active.png"), full_page=True)
        await browser.close()

    second_order = req(
        "POST",
        "/api/v1/commerce/manual-orders",
        {
            "sku": "vip_monthly",
            "idempotency_key": f"coupon-expiry-order2-{suffix}",
            "coupon_code": code,
        },
        uh,
    )
    result["second_order_no"] = second_order["order_no"]
    result["second_order_amount"] = second_order["amount_cents"]
    result["passed"] = True
    (HERE / "run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
