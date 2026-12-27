"""PLAN-D05：预览无写入，丢回执后换页查询，重新登录只看到一次。"""

import os

from check_release_ui import LEARNER, server
from playwright.sync_api import expect, sync_playwright


def main():
    expect.set_options(timeout=15000)
    with server() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        calls = []

        def route_request(route):
            req = route.request
            if not req.url.startswith(origin + "/"):
                return route.abort()
            if req.url.endswith("/v3/task-series") and req.method == "POST":
                calls.append(req.post_data_json["series_id"])
                assert route.fetch().ok
                return route.abort("connectionreset")
            return route.continue_()

        def device(width):
            ctx = browser.new_context(
                base_url=origin,
                service_workers="block",
                viewport={"width": width, "height": 844},
                reduced_motion="reduce",
            )
            ctx.route("**/*", route_request)
            assert ctx.request.post(
                "/api/v1/auth/login", data={"email": LEARNER[0], "password": LEARNER[1]}
            ).ok
            page = ctx.new_page()
            page.set_default_timeout(15000)
            page.add_init_script(
                "sessionStorage.setItem('yanshi:brand-opening:v2','seen')"
            )
            page.goto("/tasks")
            return page

        page = device(390)
        page.locator(".task-add").click()
        page.get_by_placeholder("如：高数极限章节习题做完").fill("离线重连后的系列")
        page.get_by_label("创建重复任务").check()
        page.get_by_label("重复方式").select_option("monthly")
        page.get_by_label("开始日期", exact=True).fill("2028-01-31")
        page.get_by_label("生成次数").fill("3")
        page.get_by_role("button", name="预览排期").click()
        preview = page.locator(".series-preview")
        expect(preview).to_contain_text("2028-03-31")
        expect(preview).to_contain_text("2028-05-31")
        assert not calls
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.get_by_role("button", name="确认生成 3 项").click()
        expect(
            page.locator(".task-row").filter(has_text="离线重连后的系列")
        ).to_have_count(3)
        page.context.close()
        second = device(1366)
        expect(
            second.locator(".task-row").filter(has_text="离线重连后的系列")
        ).to_have_count(3)
        assert len(calls) == 1
        print("390 月末跳过无效日期，回执丢失后查单，1366 新设备仅三项")
        browser.close()


if __name__ == "__main__":
    main()
