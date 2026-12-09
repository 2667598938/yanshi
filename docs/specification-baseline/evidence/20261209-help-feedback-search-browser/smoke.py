"""帮助反馈后台搜索与分页浏览器验收。"""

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
    batch = f"batch_{suffix}"
    email = f"feedback-search-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "批量反馈读者", "password": "Friend2028"},
        ah,
    )
    uh = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})[
        "access_token"
    ]
    category = req(
        "POST",
        "/api/v1/admin/help/categories",
        {
            "name": "反馈搜索验收",
            "slug": f"feedback-search-{suffix}",
            "description": "",
            "sort_order": 0,
        },
        ah,
    )
    for index in range(21):
        article = req(
            "POST",
            "/api/v1/admin/help/articles",
            {
                "category_id": category["id"],
                "title": f"反馈批量文章 {index + 1:02d}",
                "slug": f"feedback-search-{suffix}-{index}",
                "summary": "",
                "content": "用于验证反馈搜索与分页。",
                "tags": [],
            },
            ah,
        )
        req("POST", f"/api/v1/admin/help/articles/{article['id']}/publish", {}, ah)
        req(
            "POST",
            f"/api/v1/help/articles/{article['slug']}/feedback",
            {"helpful": False, "comment": f"{batch} 第 {index + 1:02d} 条反馈"},
            uh,
        )
    result = {"batch": batch, "total": 21, "user": email}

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
        await page.wait_for_timeout(700)
        await page.locator(".feedback-search input").fill(batch)
        await page.get_by_role("button", name="搜索").click()
        await page.wait_for_timeout(800)
        body = await page.locator("body").inner_text()
        result["count_text"] = "共 21 条" in body
        assert result["count_text"]
        result["page1_cards"] = await page.locator("article.card").count()
        assert result["page1_cards"] == 20
        result["page1_label"] = "1–20 / 21" in body
        assert result["page1_label"]
        await page.screenshot(path=str(HERE / "01-feedback-search-page1.png"), full_page=True)

        await page.get_by_role("button", name="下一页").click()
        await page.wait_for_timeout(800)
        page2 = await page.locator("body").inner_text()
        result["page2_cards"] = await page.locator("article.card").count()
        assert result["page2_cards"] == 1
        result["page2_label"] = "21–21 / 21" in page2
        assert result["page2_label"]
        await page.screenshot(path=str(HERE / "02-feedback-search-page2.png"), full_page=True)

        unique = f"{batch} 第 07 条反馈"
        await page.locator(".feedback-search input").fill(unique)
        await page.get_by_role("button", name="搜索").click()
        await page.wait_for_timeout(800)
        single = await page.locator("body").inner_text()
        result["single_total"] = "共 1 条" in single
        result["single_comment"] = unique in single
        assert result["single_total"] and result["single_comment"]
        await page.screenshot(path=str(HERE / "03-feedback-single-result.png"), full_page=True)
        await browser.close()

    result["passed"] = True
    (HERE / "run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
