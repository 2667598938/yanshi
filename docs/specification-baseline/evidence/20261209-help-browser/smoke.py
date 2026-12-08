"""帮助中心真实 Chromium 验收：后台建分类/文章/发布、用户检索阅读反馈、后台统计。"""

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
    email = f"help-reader-{suffix}@test.com"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "帮助中心读者", "password": "Friend2028"},
        ah,
    )
    title = f"人工订单怎么付款 {suffix}"
    slug = f"manual-pay-{suffix}"
    result = {"user": email, "title": title, "slug": slug}
    shot_dir = os.path.dirname(os.path.abspath(__file__))

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        admin_context = await browser.new_context(viewport={"width": 1366, "height": 900})
        user_context = await browser.new_context(viewport={"width": 1366, "height": 900})
        page = await admin_context.new_page()
        errors, failed, auth_probes = [], [], []
        for target in (page,):
            target.on(
                "console",
                lambda m: auth_probes.append(m.text)
                if m.type == "error" and "401" in m.text
                else (errors.append(m.text) if m.type == "error" else None),
            )
            target.on(
                "response",
                lambda r: auth_probes.append(f"{r.status} {r.url}")
                if r.status == 401 and "/auth/" in r.url
                else (failed.append(f"{r.status} {r.url}") if r.status >= 400 else None),
            )
        await login(page, ADMIN_EMAIL, ADMIN_PASSWORD)
        await page.goto(ORIGIN + "/admin/help", wait_until="domcontentloaded")
        await page.wait_for_timeout(900)
        await page.get_by_role("button", name="新建分类").click()
        await page.wait_for_timeout(300)
        category_form = page.locator(".form")
        await category_form.locator("input").nth(0).fill(f"会员支付 {suffix}")
        await category_form.locator("input").nth(1).fill(f"billing-{suffix}")
        await category_form.locator("input").nth(2).fill("购买、付款与退款")
        await page.get_by_role("button", name="创建").click()
        await page.wait_for_timeout(800)

        await page.get_by_role("button", name="新建文章").click()
        await page.wait_for_timeout(400)
        article_form = page.locator(".form")
        await article_form.locator("select").select_option(label=f"会员支付 {suffix}")
        await article_form.locator("input[placeholder='manual-order-payment']").fill(slug)
        await article_form.locator("label", has_text="标题").locator("input").fill(title)
        await article_form.locator("label", has_text="摘要").locator("input").fill("联系管理员并上传付款凭证")
        await article_form.locator("textarea").fill("先在会员页创建人工订单，再联系管理员获取收款方式，最后上传付款凭证等待审核。")
        await article_form.locator("input[placeholder='逗号分隔']").fill("付款,人工订单")
        await page.get_by_role("button", name="保存草稿").click()
        await page.wait_for_timeout(900)
        card = page.locator("article.card", has_text=title)
        await card.wait_for()
        await card.get_by_role("button", name="发布").click()
        await page.wait_for_timeout(900)
        result["admin_created_published"] = True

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
        await up.goto(ORIGIN + "/help", wait_until="domcontentloaded")
        await up.wait_for_timeout(1000)
        await up.locator(".search input").fill("人工订单")
        await up.locator(".search button").click()
        await up.wait_for_timeout(900)
        body = await up.locator("body").inner_text()
        assert title in body, body[:600]
        result["search_visible"] = True
        await up.locator(".row", has_text=title).click()
        await up.wait_for_timeout(800)
        body = await up.locator("body").inner_text()
        assert "上传付款凭证" in body, body[:800]
        result["article_opened"] = True
        await up.get_by_role("button", name="有帮助").click()
        await up.wait_for_timeout(700)
        result["feedback_submitted"] = True
        await up.screenshot(path=os.path.join(shot_dir, "01-user-help-article.png"), full_page=True)

        await page.goto(ORIGIN + "/admin/help", wait_until="domcontentloaded")
        await page.wait_for_timeout(900)
        body = await page.locator("body").inner_text()
        assert title in body, body[:600]
        assert "有帮助" in body, body[:600]
        result["admin_stats_visible"] = True
        await page.screenshot(path=os.path.join(shot_dir, "02-admin-help-stats.png"), full_page=True)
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
