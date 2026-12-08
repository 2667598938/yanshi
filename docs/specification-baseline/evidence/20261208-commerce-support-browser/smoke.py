import asyncio, json, os, time, urllib.request
import requests
from playwright.async_api import async_playwright

API = "http://127.0.0.1:8000/api/v1"
ORIGIN = "http://127.0.0.1:27341"
ADMIN_EMAIL = os.environ.get("YANSHI_ADMIN_EMAIL", "2667598938@qq.com")
ADMIN_PASSWORD = os.environ["YANSHI_ADMIN_PASSWORD"]

def post(path, body, token=None):
    headers = {"Content-Type": "application/json"}
    if token: headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(API + path, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())["data"]

def put(path, body, token):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode(), headers={"Content-Type":"application/json","Authorization":"Bearer "+token}, method="PUT")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())["data"]

async def type_into(page, selector, text):
    el = page.locator(selector).first
    await el.click()
    await page.keyboard.type(text)

async def main():
    admin = post("/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    ah = admin["access_token"]
    put("/admin/commerce/config", {"payment_mode": "sandbox"}, ah)
    email = f"browser-buyer-{int(time.time())}@test.com"
    post("/admin/members", {"email": email, "nickname": "浏览器买家", "password": "Friend2028"}, ah)
    result = {"email": email, "admin_config": "sandbox"}

    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        context = await browser.new_context(viewport={"width": 1366, "height": 900})
        page = await context.new_page()
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        await page.goto(ORIGIN + "/login", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        await page.get_by_role("button", name="账号密码").click()
        await page.wait_for_timeout(300)
        await type_into(page, "#auth-email", email)
        await type_into(page, "#auth-password", "Friend2028")
        await page.locator(".primary-btn").click()
        await page.wait_for_timeout(1500)
        assert "/login" not in page.url, page.url
        await page.goto(ORIGIN + "/vip", wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)
        text = await page.locator("body").inner_text()
        assert "购买" in text, text[:500]
        await page.locator(".buy-btn").first.click()
        await page.wait_for_url("**/orders/**", timeout=15000)
        await page.wait_for_timeout(1200)
        order_url = page.url
        assert "待支付" in await page.locator("body").inner_text()
        await page.get_by_role("button", name="沙箱模拟支付").click()
        await page.wait_for_timeout(1500)
        body = await page.locator("body").inner_text()
        assert "已开通" in body, body[:600]
        result["order_url"] = order_url
        result["order_fulfilled"] = True

        await page.goto(ORIGIN + "/support", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        await page.locator("select").first.select_option("payment")
        subject = "浏览器验收-退款咨询"
        await type_into(page, 'input[placeholder="问题标题"]', subject)
        await type_into(page, 'textarea[placeholder*="请描述"]', "沙箱订单已完成，想确认退款流程是否可走后台审核。")
        await page.get_by_role("button", name="提交工单").click()
        await page.wait_for_url("**/support/**", timeout=15000)
        await page.wait_for_timeout(1200)
        assert subject in await page.locator("body").inner_text()
        ticket_url = page.url
        result["ticket_url"] = ticket_url

        admin_ctx = await browser.new_context(viewport={"width": 1366, "height": 900})
        ap = await admin_ctx.new_page()
        await ap.goto(ORIGIN + "/login", wait_until="domcontentloaded")
        await ap.wait_for_timeout(1200)
        await ap.get_by_role("button", name="账号密码").click()
        await ap.wait_for_timeout(300)
        await type_into(ap, "#auth-email", ADMIN_EMAIL)
        await type_into(ap, "#auth-password", ADMIN_PASSWORD)
        await ap.locator(".primary-btn").click()
        await ap.wait_for_timeout(1500)
        await ap.goto(ORIGIN + "/admin/commerce", wait_until="domcontentloaded")
        await ap.wait_for_timeout(1200)
        admin_text = await ap.locator("body").inner_text()
        assert "商业化与财务" in admin_text and "沙箱" in admin_text, admin_text[:500]
        result["admin_commerce"] = True
        await ap.goto(ORIGIN + "/admin/support", wait_until="domcontentloaded")
        await ap.wait_for_timeout(1200)
        assert subject in await ap.locator("body").inner_text(), (await ap.locator("body").inner_text())[:500]
        result["admin_support"] = True
        result["console_errors"] = errors[:10]
        await browser.close()
    print(json.dumps(result, ensure_ascii=False))

asyncio.run(main())
