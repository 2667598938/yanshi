"""EXM-D02 纸笔场次。回执丢失、刷新、异端接管和封卷。"""

import os

from check_release_ui import LEARNER, server
from playwright.sync_api import expect, sync_playwright


def main():
    expect.set_options(timeout=15000)
    with server() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        lost = []

        def route_request(route):
            req = route.request
            if not req.url.startswith(origin + "/"):
                return route.abort()
            if not lost and "/v3/strict-exams/" in req.url and req.method == "POST":
                lost.append(req.post_data_json["command_id"])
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
            page.goto("/papers")
            page.get_by_role("button", name="开始或回查").click()
            return page

        phone = device(390)
        phone.get_by_placeholder("例如：数学").fill("数学")
        phone.get_by_role("button", name="确认开始严格模考").click()
        phone.get_by_label("答题稿", exact=True).fill("一 A，二 C")
        phone.get_by_role("button", name="保存答题稿").click()
        expect(phone.locator(".strict-exam [role=alert]")).to_contain_text("回查")
        phone.reload()
        phone.get_by_role("button", name="开始或回查").click()
        expect(phone.locator(".strict-exam textarea")).to_have_value("一 A，二 C")
        desktop = device(1366)
        expect(desktop.locator(".strict-exam textarea")).not_to_be_editable()
        desktop.get_by_role("button", name="接管答题").click()
        desktop.get_by_role("button", name="确认接管").click()
        expect(desktop.locator(".strict-exam textarea")).to_be_editable()
        phone.locator(".strict-exam textarea").fill("未确认草稿")
        phone.get_by_role("button", name="保存答题稿").click()
        expect(phone.locator(".strict-exam [role=alert]")).to_contain_text("回查")
        phone.get_by_role("button", name="回查场次").click()
        expect(phone.locator(".strict-exam pre")).to_have_text("未确认草稿")
        desktop.get_by_role("button", name="提前交卷").click()
        desktop.get_by_role("button", name="确认交卷").click()
        expect(desktop.locator(".strict-exam")).to_contain_text("已交卷")
        phone.get_by_role("button", name="回查场次").click()
        expect(phone.locator(".strict-exam")).to_contain_text("已交卷")
        expect(phone.locator(".strict-exam textarea")).to_have_value("一 A，二 C")
        assert len(lost) == 1
        browser.close()
        print("390 回执丢失后刷新回查，1366 接管，旧端拒写保留候选，双端同一封卷。")


if __name__ == "__main__":
    main()
