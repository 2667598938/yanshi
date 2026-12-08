"""本地全栈浏览器冒烟：管理员登录 + 游客任务持久化。

前置：后端 127.0.0.1:8000（SQLite 已迁移并 seed）、前端 127.0.0.1:27341。
运行：YANSHI_ADMIN_PASSWORD=... python3 smoke.py
"""

import asyncio
import json
import os

from playwright.async_api import async_playwright

ORIGIN = "http://127.0.0.1:27341"
ADMIN_EMAIL = os.environ.get("YANSHI_ADMIN_EMAIL", "2667598938@qq.com")
ADMIN_PASSWORD = os.environ["YANSHI_ADMIN_PASSWORD"]


async def type_into(page, selector, text):
    element = page.locator(selector).first
    await element.click()
    await page.keyboard.type(text)


async def main():
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(args=["--no-sandbox"])
        context = await browser.new_context(viewport={"width": 1366, "height": 900})
        page = await context.new_page()
        errors = []
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)

        await page.goto(f"{ORIGIN}/login", wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)
        await type_into(page, "#auth-email", ADMIN_EMAIL)
        await type_into(page, "#auth-password", ADMIN_PASSWORD)
        await page.locator(".primary-btn").click()
        await page.wait_for_url("**/admin", timeout=15000)
        admin_text = await page.locator("body").inner_text()
        assert "管理概览" in admin_text

        guest_context = await browser.new_context(viewport={"width": 390, "height": 844})
        guest = await guest_context.new_page()
        await guest.goto(f"{ORIGIN}/guest/tasks", wait_until="domcontentloaded")
        await guest.wait_for_timeout(1200)
        await guest.get_by_role("button", name="新建任务").click()
        await type_into(guest, 'input[placeholder="如：高数极限章节习题做完"]', "验收-游客本机任务")
        await guest.get_by_role("button", name="保存", exact=True).click()
        await guest.wait_for_timeout(1200)
        await guest.reload(wait_until="domcontentloaded")
        await guest.wait_for_timeout(1200)
        guest_text = await guest.locator("body").inner_text()
        assert "验收-游客本机任务" in guest_text, guest_text[:300]

        print(
            json.dumps(
                {
                    "browser": browser.version,
                    "login_url": page.url,
                    "admin_heading": True,
                    "guest_task_created_and_persisted": True,
                    "console_errors": errors[:10],
                },
                ensure_ascii=False,
            )
        )
        await browser.close()


asyncio.run(main())
