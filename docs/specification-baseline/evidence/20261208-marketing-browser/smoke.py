"""营销活动真实 Chromium 验收：管理员创建发布、用户领取、后台查看真实统计。

边界：本地开发库与测试账号，仅用于验收，不代表生产支付或真实用户增长。
"""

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


def post(path, body, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    r = requests.post(API + path, json=body, headers=headers, timeout=20)
    r.raise_for_status()
    return r.json()["data"]


async def type_into(page, selector, value):
    field = page.locator(selector)
    await field.click()
    await field.type(value, delay=10)


async def main():
    if not ADMIN_PASSWORD:
        raise SystemExit("需要 YANSHI_ADMIN_PASSWORD")
    admin = post("/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    suffix = str(int(time.time()))[-8:]
    email = f"marketing-buyer-{suffix}@test.com"
    post(
        "/api/v1/admin/members",
        {"email": email, "nickname": "活动体验官", "password": "Friend2028"},
        ah,
    )
    campaign = post(
        "/api/v1/admin/marketing/campaigns",
        {
            "code": f"browser_token_{suffix}",
            "activity_type": "token_gift",
            "title": "浏览器验收 Token 福利",
            "subtitle": "领取 100 Token，验证真实活动闭环",
            "description": "本地浏览器验收活动。",
            "audience": "all",
            "total_quota": 20,
            "per_user_limit": 1,
            "budget_cents": 5000,
            "unit_cost_cents": 100,
            "reward_type": "token_units",
            "reward_value": {"units": 100},
            "reward_valid_days": 30,
            "auto_approve": True,
            "placements": ["activity", "home"],
            "config": {"condition": {}},
        },
        ah,
    )
    published = post(
        f"/api/v1/admin/marketing/campaigns/{campaign['id']}/status", {"status": "published"}, ah
    )
    result = {
        "campaign_id": campaign["id"],
        "campaign_code": campaign["code"],
        "user": email,
        "published": published["status"],
        "notified_users": published.get("notified_users", 0),
    }
    shot_dir = os.path.dirname(os.path.abspath(__file__))

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 900})
        page = await context.new_page()
        errors = []
        failed = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on(
            "response",
            lambda r: failed.append(f"{r.status} {r.url}") if r.status >= 400 else None,
        )
        await page.goto(ORIGIN + "/login", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        tab = page.get_by_role("button", name="账号密码")
        if await tab.count():
            await tab.click()
        await page.wait_for_timeout(300)
        await type_into(page, "#auth-email", email)
        await type_into(page, "#auth-password", "Friend2028")
        await page.locator(".primary-btn").click()
        await page.wait_for_timeout(1500)
        assert "/login" not in page.url, page.url
        await page.goto(ORIGIN + "/activities", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        body = await page.locator("body").inner_text()
        assert "浏览器验收 Token 福利" in body, body[:500]
        result["campaign_visible"] = True
        await page.get_by_role("button", name="立即参与").first.click()
        await page.wait_for_timeout(1200)
        body = await page.locator("body").inner_text()
        assert "已发放" in body or "领取成功" in body, body[:600]
        result["claim_granted"] = True
        await page.screenshot(
            path=os.path.join(shot_dir, "01-user-claimed.png"), full_page=True
        )

        ap = await context.new_page()
        await ap.goto(ORIGIN + "/login", wait_until="domcontentloaded")
        await ap.wait_for_timeout(1200)
        tab = ap.get_by_role("button", name="账号密码")
        if await tab.count():
            await tab.click()
        await type_into(ap, "#auth-email", ADMIN_EMAIL)
        await type_into(ap, "#auth-password", ADMIN_PASSWORD)
        await ap.locator(".primary-btn").click()
        await ap.wait_for_timeout(1500)
        await ap.goto(ORIGIN + "/admin/marketing", wait_until="domcontentloaded")
        await ap.wait_for_timeout(1200)
        body = await ap.locator("body").inner_text()
        assert "浏览器验收 Token 福利" in body, body[:600]
        result["admin_sees_campaign"] = True
        card = ap.locator(".campaign", has_text="浏览器验收 Token 福利").first
        await card.get_by_role("button", name="数据").click()
        await ap.wait_for_timeout(1200)
        stats = await ap.locator(".stat-grid").inner_text()
        assert "曝光人数" in stats and "参与人数" in stats, stats
        result["admin_stats"] = stats.replace("\n", " ")
        await ap.screenshot(
            path=os.path.join(shot_dir, "02-admin-stats.png"), full_page=False
        )
        errors = [e for e in errors if "401" not in e]
        failed = [f for f in failed if "/auth/refresh" not in f]
        result["console_errors"] = errors
        result["failed_responses"] = failed
        await browser.close()

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
