"""用户分群真实 Chromium 验收：后台建规则、预览命中、公告按分群触达。"""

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
    email = f"segment-viewer-{suffix}@test.com"
    code = f"support-{suffix}"
    admin = req("POST", "/api/v1/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    req(
        "POST",
        "/api/v1/admin/members",
        {"email": email, "nickname": "分群读者", "password": "Friend2028"},
        ah,
    )
    uh = req("POST", "/api/v1/auth/login", {"email": email, "password": "Friend2028"})[
        "access_token"
    ]
    req(
        "POST",
        "/api/v1/support/tickets",
        {
            "category": "account",
            "subject": f"分群验收工单 {suffix}",
            "description": "用于验证按客服行为分群。",
        },
        uh,
    )
    result = {"user": email, "segment_code": code}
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
                if r.status == 429 and "/group/presence" in r.url
                else (failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            ),
        )
        await login(page, ADMIN_EMAIL, ADMIN_PASSWORD)
        await page.goto(ORIGIN + "/admin/segments", wait_until="domcontentloaded")
        await page.wait_for_timeout(900)
        await page.get_by_role("button", name="新建分群").click()
        await page.wait_for_timeout(300)
        form = page.locator(".form")
        await form.locator("input").nth(0).fill(code)
        await form.locator("input").nth(1).fill(f"客服回访分群 {suffix}")
        await form.locator("input").nth(2).fill("提过客服工单的用户")
        await form.locator("label", has_text="提交过客服工单").locator("input").check()
        await page.get_by_role("button", name="预览人数").click()
        await page.wait_for_timeout(700)
        preview = await page.locator(".preview").inner_text()
        match = __import__("re").search(r"当前命中 (\d+) 人", preview)
        assert match and int(match.group(1)) >= 1, preview
        result["preview_count"] = int(match.group(1))
        result["preview_works"] = True
        await page.get_by_role("button", name="保存分群").click()
        await page.wait_for_timeout(900)
        card = page.locator("article.card", has_text=code)
        await card.wait_for()
        body = await card.inner_text()
        assert __import__("re").search(r"\d+ 人", body), body
        result["segment_card_visible"] = True
        await page.screenshot(path=os.path.join(shot_dir, "01-admin-segment.png"), full_page=True)

        notice = req(
            "POST",
            "/api/v1/admin/notices",
            {
                "title": f"客服分群公告 {suffix}",
                "content": "只有提交过客服工单的用户能看到这条公告。",
                "audience": "segment",
                "audience_value": [code],
                "placements": ["home"],
            },
            ah,
        )
        req("POST", f"/api/v1/admin/notices/{notice['id']}/publish", None, ah)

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
                if r.status == 429 and "/group/presence" in r.url
                else (failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            ),
        )
        await login(up, email, "Friend2028")
        await up.goto(ORIGIN + "/", wait_until="domcontentloaded")
        await up.wait_for_timeout(1100)
        body = await up.locator("body").inner_text()
        assert f"客服分群公告 {suffix}" in body, body[:700]
        result["targeted_notice_visible"] = True
        await up.screenshot(path=os.path.join(shot_dir, "02-user-segment-notice.png"), full_page=True)
        await browser.close()

    result["console_errors"] = errors
    result["failed_responses"] = failed
    result["expected_auth_probes"] = auth_probes
    result["expected_rate_limits"] = rate_probes
    assert not errors, errors
    assert not failed, failed
    with open(os.path.join(shot_dir, "run.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


asyncio.run(main())
