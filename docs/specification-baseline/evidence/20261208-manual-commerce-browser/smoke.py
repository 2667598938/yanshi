"""真实 Chromium 人工交易闭环：联系方式、人工订单、凭证、后台确认与履约。"""

import asyncio
import json
import os
import time
import urllib.request

from playwright.async_api import async_playwright

API = "http://127.0.0.1:8000/api/v1"
ORIGIN = "http://127.0.0.1:27341"
ADMIN_EMAIL = os.environ.get("YANSHI_ADMIN_EMAIL", "browser-admin@test.com")
ADMIN_PASSWORD = os.environ["YANSHI_ADMIN_PASSWORD"]
PROOF_IMAGE = os.environ.get(
    "YANSHI_PROOF_IMAGE",
    "/home/user/Doubao/chats/38459272036245762/yanshi/docs/screenshots/ai-mobile.png",
)


def post(path, body, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(
        API + path, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())["data"]


def put(path, body, token):
    req = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
        method="PUT",
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())["data"]


def get(path, token=None, method="GET"):
    headers = {"Authorization": "Bearer " + token} if token else {}
    req = urllib.request.Request(API + path, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())["data"]


def patch(path, body, token):
    req = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
        method="PATCH",
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())["data"]


async def type_into(page, selector, text):
    el = page.locator(selector).first
    await el.click()
    await page.keyboard.type(text)


async def main():
    admin = post("/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    put("/admin/commerce/config", {"payment_mode": "manual"}, ah)
    contact_body = {
        "name": "官方微信客服",
        "category": "official_customer",
        "channel": "wechat",
        "account": "yanshi_manual_service",
        "contact_name": "研时小助手",
        "note": "添加后发送人工订单号",
        "service_hours": "每天 9:00-22:00",
        "placements": ["vip", "token", "support"],
        "audience": "all",
        "active": True,
    }
    existing_contacts = get("/admin/operation/contacts", ah)
    existing = next((c for c in existing_contacts if c["name"] == "官方微信客服" and c["active"]), None)
    if existing:
        contact = patch(f"/admin/operation/contacts/{existing['id']}", contact_body, ah)
    else:
        contact = post("/admin/operation/contacts", contact_body, ah)
    email = f"manual-buyer-{int(time.time())}@test.com"
    post(
        "/admin/members",
        {"email": email, "nickname": "人工买家", "password": "Friend2028"},
        ah,
    )
    result = {"email": email, "contact_id": contact["id"], "payment_mode": "manual"}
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
        page.on("response", lambda r: failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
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

        await page.goto(ORIGIN + "/vip", wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)
        body = await page.locator("body").inner_text()
        assert "人工购买" in body, body[:600]
        assert "官方微信客服" in body, body[:600]
        await page.locator(".buy-btn").first.click()
        await page.wait_for_url("**/manual-orders/**", timeout=15000)
        await page.wait_for_timeout(1200)
        order_url = page.url
        body = await page.locator("body").inner_text()
        assert "待联系" in body, body[:600]
        assert "yanshi_manual_service" in body, body[:600]
        result["order_url"] = order_url
        await page.screenshot(path=os.path.join(shot_dir, "01-manual-order.png"), full_page=True)
        await page.get_by_role("button", name="我已联系管理员，标记待付款").click()
        await page.wait_for_timeout(1000)
        assert "待付款" in await page.locator("body").inner_text()
        result["contacted"] = True

        await page.locator('input[type="file"]').set_input_files(PROOF_IMAGE)
        await page.wait_for_timeout(800)
        await page.get_by_role("button", name="提交审核").click()
        await page.wait_for_timeout(1500)
        body = await page.locator("body").inner_text()
        assert "待审核" in body, body[:700]
        result["proof_submitted"] = True
        await page.screenshot(path=os.path.join(shot_dir, "02-proof-submitted.png"), full_page=True)

        admin_ctx = await browser.new_context(viewport={"width": 1366, "height": 900})
        ap = await admin_ctx.new_page()
        await ap.goto(ORIGIN + "/login", wait_until="domcontentloaded")
        await ap.wait_for_timeout(1000)
        tab = ap.get_by_role("button", name="账号密码")
        if await tab.count():
            await tab.click()
        await ap.wait_for_timeout(300)
        await type_into(ap, "#auth-email", ADMIN_EMAIL)
        await type_into(ap, "#auth-password", ADMIN_PASSWORD)
        await ap.locator(".primary-btn").click()
        await ap.wait_for_timeout(1500)
        await ap.goto(ORIGIN + "/admin/manual-orders", wait_until="domcontentloaded")
        await ap.wait_for_timeout(1200)
        await ap.locator(".table .row").first.click()
        await ap.wait_for_timeout(800)
        body = await ap.locator("body").inner_text()
        assert "待审核" in body, body[:700]
        assert "已提交付款凭证" in body, body[:700]
        await ap.get_by_role("button", name="确认已收款").click()
        await ap.wait_for_timeout(1200)
        body = await ap.locator("body").inner_text()
        assert "已确认收款" in body, body[:700]
        await ap.get_by_role("button", name="开通/发放").click()
        await ap.wait_for_timeout(1200)
        body = await ap.locator("body").inner_text()
        assert "已履约" in body, body[:700]
        result["admin_confirmed"] = True
        result["admin_fulfilled"] = True
        await ap.screenshot(path=os.path.join(shot_dir, "03-admin-fulfilled.png"), full_page=False)

        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        body = await page.locator("body").inner_text()
        assert "已履约" in body, body[:700]
        result["user_sees_fulfilled"] = True

        await page.goto(ORIGIN + "/support", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        assert "官方微信客服" in await page.locator("body").inner_text()
        result["support_contacts"] = True

        result["console_errors"] = [e for e in errors if "401" not in e]
        result["failed_responses"] = [f for f in failed if "/auth/refresh" not in f]
        await browser.close()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
