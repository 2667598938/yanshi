"""定向公告真实 Chromium 验收：后台建公告/发布、用户首页看到、已读后后台统计。

边界：本地开发库与测试账号，仅用于验收；不声称短信、邮件或外部推送送达。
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
    email = f"notice-reader-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "公告读者", "password": "Friend2028"},
        ah,
    )
    user = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})
    uh = user["access_token"]
    title = f"浏览器验收公告 {suffix}"
    result = {"user": email, "title": title}
    shot_dir = os.path.dirname(os.path.abspath(__file__))

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        admin_context = await browser.new_context(viewport={"width": 1366, "height": 900})
        user_context = await browser.new_context(viewport={"width": 1366, "height": 900})
        page = await admin_context.new_page()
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
        await page.goto(ORIGIN + "/admin/notices", wait_until="domcontentloaded")
        await page.wait_for_timeout(900)
        await page.get_by_role("button", name="新建公告").click()
        await page.wait_for_timeout(400)
        form = page.locator(".form")
        await form.locator("input").nth(0).fill(title)
        await form.locator("textarea").fill("今晚 23:00 短时维护，请提前保存学习记录。")
        await form.locator("input[placeholder='/messages']").fill("/messages")
        await page.get_by_role("button", name="保存草稿").click()
        await page.wait_for_timeout(900)
        card = page.locator("article.card", has_text=title)
        await card.wait_for()
        await card.get_by_role("button", name="发布").click()
        await page.wait_for_timeout(900)
        body = await page.locator("body").inner_text()
        assert "已发布" in body, body[:800]
        result["admin_created_and_published"] = True

        messages = req("GET", "/api/v1/messages", None, uh)
        row = next(x for x in messages if x["title"] == title)
        result["message_id"] = row["id"]

        up = await user_context.new_page()
        up.on(
            "console",
            lambda m: auth_probes.append(m.text)
            if m.type == "error" and "401" in m.text
            else (errors.append(m.text) if m.type == "error" else None),
        )
        up.on(
            "response",
            lambda r: auth_probes.append(f"{r.status} {r.url}")
            if r.status == 401 and "/auth/" in r.url
            else (failed.append(f"{r.status} {r.url}") if r.status >= 400 else None),
        )
        await login(up, email, "Friend2028")
        await up.goto(ORIGIN + "/", wait_until="domcontentloaded")
        await up.wait_for_timeout(1200)
        body = await up.locator("body").inner_text()
        assert title in body, body[:500]
        result["home_banner_visible"] = True
        await up.screenshot(path=os.path.join(shot_dir, "01-user-home-notice.png"), full_page=True)

        await up.goto(ORIGIN + "/messages", wait_until="domcontentloaded")
        await up.wait_for_timeout(900)
        body = await up.locator("body").inner_text()
        assert title in body, body[:600]
        result["message_center_visible"] = True
        req("POST", f"/api/v1/messages/{row['id']}/read", None, uh)
        await up.wait_for_timeout(500)

        await page.goto(ORIGIN + "/admin/notices", wait_until="domcontentloaded")
        await page.wait_for_timeout(900)
        await page.locator("article.card", has_text=title).get_by_role("button", name="数据").click()
        await page.wait_for_timeout(700)
        stats_text = await page.locator(".stats").inner_text()
        assert "真实已读" in stats_text and "阅读率" in stats_text, stats_text
        result["stats"] = stats_text.replace("\n", " ")[:200]
        await page.screenshot(path=os.path.join(shot_dir, "02-admin-notice-stats.png"), full_page=True)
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
