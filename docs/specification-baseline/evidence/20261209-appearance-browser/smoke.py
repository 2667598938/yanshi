"""网站装修真实 Chromium 验收：后台建草稿、发布，用户首页与导航生效。"""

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
    await page.wait_for_timeout(1500)


async def main():
    if not ADMIN_PASSWORD:
        raise SystemExit("需要 YANSHI_ADMIN_PASSWORD")
    suffix = str(int(time.time()))[-8:]
    email = f"theme-viewer-{suffix}@test.com"
    brand = f"砚时{suffix}"
    hero = f"把今天写进成绩单 {suffix}"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "装修读者", "password": "Friend2028"},
        ah,
    )
    result = {"user": email, "brand": brand}
    shot_dir = os.path.dirname(os.path.abspath(__file__))

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path="/usr/local/bin/chromium", args=["--no-sandbox"]
        )
        admin_context = await browser.new_context(viewport={"width": 1366, "height": 900})
        user_context = await browser.new_context(viewport={"width": 1366, "height": 900})
        page = await admin_context.new_page()
        errors, failed, auth_probes, rate_probes = [], [], [], []
        page.on(
            "console",
            lambda m: auth_probes.append(m.text)
            if m.type == "error" and "401" in m.text
            else (
                rate_probes.append(m.text)
                if m.type == "error" and "429" in m.text
                else (errors.append(m.text) if m.type == "error" else None)
            ),
        )
        page.on(
            "response",
            lambda r: auth_probes.append(f"{r.status} {r.url}")
            if r.status == 401 and "/auth/" in r.url
            else (
                rate_probes.append(f"{r.status} {r.url}")
                if r.status == 429
                else (failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            ),
        )
        await login(page, ADMIN_EMAIL, ADMIN_PASSWORD)
        await page.goto(ORIGIN + "/admin/appearance", wait_until="domcontentloaded")
        await page.wait_for_timeout(900)
        await page.get_by_role("button", name="新建草稿").click()
        await page.wait_for_timeout(300)
        await page.locator("label", has_text="版本名称").locator("input").fill(f"验收装修 {suffix}")
        await page.locator("label", has_text="品牌名称").locator("input").fill(brand)
        await page.locator("label", has_text="品牌标语").locator("input").fill("今天只做一件事")
        await page.locator("label", has_text="导航副标题").locator("input").fill("安静地向前")
        await page.locator("label", has_text="主标题").locator("input").fill(hero)
        await page.locator("label", has_text="副标题").locator("textarea").fill("专注二十五分钟，然后复盘。")
        await page.locator("label", has_text="在登录后的首页展示主视觉横幅").locator("input").check()
        await page.locator("label", has_text="页脚文案").locator("input").fill("砚时 · 每一颗专注都算数")
        await page.locator("label", has_text="主色").locator("input[type=color]").fill("#0f766e")
        await page.locator("label", has_text="强调色").locator("input[type=color]").fill("#14b8a6")
        preview = await page.locator(".preview").inner_text()
        assert brand in preview and hero in preview, preview
        result["preview_works"] = True
        await page.get_by_role("button", name="保存草稿").click()
        await page.wait_for_timeout(900)
        assert "草稿" in await page.locator(".history").inner_text()
        result["draft_saved"] = True
        await page.get_by_role("button", name="保存并发布").click()
        await page.wait_for_timeout(1200)
        current = await page.locator(".current.card").inner_text()
        assert "v" in current and "已发布" in current, current
        result["published_version"] = current.replace("\n", " ")
        await page.screenshot(path=os.path.join(shot_dir, "01-admin-appearance.png"), full_page=True)

        public = req("GET", "/api/v1/site/appearance")
        assert public["config"]["brand_name"] == brand and public["version"] >= 1, public
        result["public_version"] = public["version"]

        up = await user_context.new_page()
        up.on(
            "console",
            lambda m: auth_probes.append(m.text)
            if m.type == "error" and "401" in m.text
            else (
                rate_probes.append(m.text)
                if m.type == "error" and "429" in m.text
                else (errors.append(m.text) if m.type == "error" else None)
            ),
        )
        up.on(
            "response",
            lambda r: auth_probes.append(f"{r.status} {r.url}")
            if r.status == 401 and "/auth/" in r.url
            else (
                rate_probes.append(f"{r.status} {r.url}")
                if r.status == 429
                else (failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            ),
        )
        await login(up, email, "Friend2028")
        await up.goto(ORIGIN + "/", wait_until="domcontentloaded")
        await up.wait_for_timeout(1200)
        body = await up.locator("body").inner_text()
        assert hero in body and brand in body, body[:800]
        nav = await up.locator(".desktop-brand").inner_text()
        assert brand in nav and "安静地向前" in nav, nav
        footer = await up.locator(".footer-brand").inner_text()
        assert "每一颗专注都算数" in footer, footer
        primary = await up.evaluate(
            "getComputedStyle(document.documentElement).getPropertyValue('--primary').trim()"
        )
        assert primary == "#0f766e", primary
        result["home_hero_visible"] = True
        result["nav_brand_visible"] = True
        result["footer_brand_visible"] = True
        result["theme_color_applied"] = primary
        await up.screenshot(path=os.path.join(shot_dir, "02-user-home-theme.png"), full_page=True)

        # 回滚：先发布一个临时版本，再在后台把 v1 回滚为新的线上版本。
        current_version = public["version"]
        temp = req(
            "POST",
            "/api/v1/admin/appearance",
            {"name": "临时二版", "config": {"brand_name": "临时二版"}},
            ah,
        )
        req("POST", f"/api/v1/admin/appearance/{temp['id']}/publish", None, ah)
        assert req("GET", "/api/v1/site/appearance")["config"]["brand_name"] == "临时二版"
        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_timeout(800)
        row = page.locator(".version-row", has_text=f"v{current_version}")
        await row.get_by_role("button", name="回滚到此版本").click()
        await page.wait_for_timeout(1000)
        current_after = await page.locator(".current.card").inner_text()
        assert f"回滚至 v{current_version}" in current_after, current_after
        assert req("GET", "/api/v1/site/appearance")["config"]["brand_name"] == brand
        result["previous_version_for_rollback"] = current_version
        result["rollback_works"] = True
        await up.reload(wait_until="domcontentloaded")
        await up.wait_for_timeout(900)
        assert brand in await up.locator(".desktop-brand").inner_text()
        await browser.close()

    result["console_errors"] = errors
    result["failed_responses"] = failed
    result["expected_auth_probes"] = auth_probes
    result["expected_rate_limits"] = rate_probes
    print(json.dumps({"errors": errors, "failed": failed, "429": rate_probes}, ensure_ascii=False))
    bad_rate = [
        item for item in rate_probes if item.startswith("429 ") and "/group/presence" not in item
    ]
    assert not bad_rate, bad_rate
    assert not errors, errors
    assert not failed, failed
    with open(os.path.join(shot_dir, "run.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


asyncio.run(main())
