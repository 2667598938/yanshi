"""在隔离服务验证对话分支，不触发生成。"""

import os

from check_release_ui import LEARNER, server
from playwright.sync_api import expect, sync_playwright

from app.tests.conftest import login
from app.tests.test_ai_history_branches import PATH, add_message


def prepare(client):
    headers = {"Authorization": "Bearer " + login(client, *LEARNER)["access_token"]}
    cid = client.post(
        PATH, headers=headers, json={"title": "合成作文", "scene": "essay"}
    ).json()["data"]["id"]
    add_message(client, cid, "user", "帮我改开头")
    add_message(client, cid, "assistant", "从主题句开始", {"run_id": "original"})
    add_message(client, cid, "user", "分支之后的问题")


def main():
    with server(prepare) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("AI_ADMIN_CHROMIUM"))
        try:
            ctx = browser.new_context(
                base_url=origin, service_workers="block", viewport={"width": 360, "height": 960},
                reduced_motion="reduce",
            )
            ctx.route(
                "**/*",
                lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort(),
            )
            assert ctx.request.post(
                "/api/v1/auth/login", data={"email": LEARNER[0], "password": LEARNER[1]}
            ).ok
            page = ctx.new_page()
            page.set_default_timeout(10000)
            page.add_init_script("sessionStorage.setItem('yanshi:brand-opening:v2','seen')")
            page.goto("/ai")
            page.get_by_role("button", name="历史对话", exact=True).click()
            dialog = page.locator("#ai-history-dialog")
            search = dialog.get_by_role("searchbox")
            search.fill("无匹配标题")
            expect(dialog.locator(".hist-meta")).to_have_count(0)
            search.fill("作文")
            dialog.locator(".hist-meta").click()
            later = page.get_by_text("分支之后的问题", exact=True)
            expect(later).to_be_visible()
            page.get_by_role("button", name="从这里分支").click()
            expect(page.get_by_text("来自原对话", exact=True).first).to_be_visible()
            expect(later).to_have_count(0)
            page.get_by_role("button", name="原对话", exact=True).click()
            expect(later).to_be_visible()
            print("360 像素搜索、分支截断和回到原对话均通过")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
