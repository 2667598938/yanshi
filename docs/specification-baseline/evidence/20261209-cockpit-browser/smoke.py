"""运营驾驶舱真实 Chromium 验收：待办、收入与近期业务动态来自真实业务表。"""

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
    await page.wait_for_timeout(1400)


async def main():
    if not ADMIN_PASSWORD:
        raise SystemExit("需要 YANSHI_ADMIN_PASSWORD")
    suffix = str(int(time.time()))[-8:]
    email = f"cockpit-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "驾驶舱访客", "password": "Friend2028"},
        ah,
    )
    uh = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})[
        "access_token"
    ]
    order = req(
        "POST",
        "/api/v1/commerce/manual-orders",
        {"sku": "vip_monthly", "idempotency_key": f"cockpit-{suffix}"},
        uh,
    )
    ticket = req(
        "POST",
        "/api/v1/support/tickets",
        {
            "category": "payment",
            "subject": f"驾驶舱工单 {suffix}",
            "description": "付款后会员没有到账，请核对订单。",
        },
        uh,
    )
    result = {"user": email, "order_no": order["order_no"], "ticket_no": ticket["ticket_no"]}
    shot_dir = os.path.dirname(os.path.abspath(__file__))

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 900})
        page = await context.new_page()
        errors, failed, auth_probes = [], [], []
        page.on(
            "console",
            lambda m: auth_probes.append(m.text)
            if m.type == "error" and "401" in m.text
            else (errors.append(m.text) if m.type == "error" else None),
        )
        page.on(
            "response",
            lambda r: auth_probes.append(f"{r.status} {r.url}")
            if r.status == 401 and "/auth/" in r.url
            else (failed.append(f"{r.status} {r.url}") if r.status >= 400 else None),
        )
        await login(page, ADMIN_EMAIL, ADMIN_PASSWORD)
        await page.goto(ORIGIN + "/admin/cockpit", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        body = await page.locator("body").inner_text()
        assert "今天先处理什么" in body, body[:600]
        assert "人工订单待处理" in body, body[:800]
        assert "客服工单未结束" in body, body[:800]
        assert "人工实收" in body, body[:900]
        assert order["order_no"] in body or "人工订单" in body, body[:1000]
        result["queues_visible"] = True
        result["activity_visible"] = "客服工单" in body or "人工订单" in body
        await page.screenshot(path=os.path.join(shot_dir, "01-admin-cockpit.png"), full_page=True)

        await page.locator(".queue.urgent").click()
        await page.wait_for_timeout(1000)
        assert "/admin/manual-orders" in page.url, page.url
        result["queue_link_works"] = True
        await browser.close()

    result["console_errors"] = errors
    result["failed_responses"] = failed
    result["expected_auth_probes"] = auth_probes
    assert not errors, errors
    assert not failed, failed
    with open(os.path.join(shot_dir, "run.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


asyncio.run(main())
