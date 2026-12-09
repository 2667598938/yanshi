"""帮助文章反馈浏览器验收：用户点“未解决”→后台查看→填备注→标记已处理。"""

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
    email = f"help-feedback-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "反馈读者", "password": "Friend2028"},
        ah,
    )
    uh = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})[
        "access_token"
    ]
    slug = f"feedback-{suffix}"
    category = req(
        "POST",
        "/api/v1/admin/help/categories",
        {"name": "反馈验收", "slug": f"category-{suffix}", "description": "", "sort_order": 0},
        ah,
    )
    article = req(
        "POST",
        "/api/v1/admin/help/articles",
        {
            "category_id": category["id"],
            "title": "反馈验收文章",
            "slug": slug,
            "summary": "",
            "content": "这是一篇帮助反馈验收文章。",
            "tags": [],
        },
        ah,
    )
    req("POST", f"/api/v1/admin/help/articles/{article['id']}/publish", {}, ah)
    comment = f"第三步截图看不清，希望补一张（{suffix}）。"
    req(
        "POST",
        f"/api/v1/help/articles/{slug}/feedback",
        {"helpful": False, "comment": comment},
        uh,
    )
    before_summary = req("GET", "/api/v1/admin/help/summary", None, ah)
    result = {"user": email, "slug": slug, "comment": comment}

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 1000})
        page = await context.new_page()
        await login(page, ADMIN_EMAIL, ADMIN_PASSWORD)
        await page.goto(ORIGIN + "/admin/help", wait_until="domcontentloaded")
        await page.wait_for_timeout(1300)
        await page.locator(".tabs button", has_text="反馈").click()
        await page.wait_for_timeout(800)
        body = await page.locator("body").inner_text()
        result["comment_visible"] = comment in body
        assert result["comment_visible"]
        card = page.locator("article.card").filter(has_text=comment).first
        result["pending_card_visible"] = await card.count()
        assert result["pending_card_visible"] == 1
        await page.screenshot(path=str(HERE / "01-help-feedback-open.png"), full_page=True)

        await card.locator(".feedback-actions input").fill("已补充第三步截图")
        await card.locator(".feedback-actions button.primary").click()
        await page.wait_for_timeout(1200)
        await page.locator(".feedback-filter select").select_option("handled")
        await page.wait_for_timeout(900)
        handled = await page.locator("body").inner_text()
        result["handled_visible"] = comment in handled and "已补充第三步截图" in handled
        assert result["handled_visible"]
        await page.screenshot(path=str(HERE / "02-help-feedback-handled.png"), full_page=True)

        after_summary = req("GET", "/api/v1/admin/help/summary", None, ah)
        result["pending_before"] = before_summary["feedback_open"]
        result["pending_after"] = after_summary["feedback_open"]
        assert after_summary["feedback_open"] == before_summary["feedback_open"] - 1

        await page.goto(ORIGIN + "/admin/cockpit", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        cockpit = await page.locator("body").inner_text()
        result["cockpit_feedback_open"] = f"{after_summary['feedback_open']} 条待处理反馈" in cockpit
        assert result["cockpit_feedback_open"]
        await page.screenshot(path=str(HERE / "03-cockpit-help-feedback.png"), full_page=True)
        await browser.close()

    result["passed"] = True
    (HERE / "run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
