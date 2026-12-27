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
        offline = []
        saves = []

        def route_request(route):
            req = route.request
            if not req.url.startswith(origin + "/"):
                return route.abort()
            if "/v3/strict-exams/" in req.url and req.method == "POST":
                if req.post_data_json["action"] == "save":
                    saves.append(req.post_data_json["command_id"])
                if offline:
                    return route.abort("internetdisconnected")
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
        # 自动保存需要服务端确认。离线写失败后，刷新只能显示本账号的候选稿。
        phone.locator(".strict-exam textarea").fill("一 A，二 B")
        expect(phone.locator(".strict-exam")).to_contain_text("第 3 版", timeout=5500)
        assert len(saves) == 2
        offline.append(True)
        phone.locator(".strict-exam textarea").fill("离线未确认")
        expect(phone.locator(".strict-exam [role=alert]")).to_contain_text("回查")
        phone.reload()
        phone.get_by_role("button", name="开始或回查").click()
        expect(phone.locator(".strict-exam textarea")).to_have_value("一 A，二 B")
        expect(phone.locator(".strict-exam pre")).to_have_text("离线未确认")
        offline.clear()
        assert len(saves) == 3
        phone.get_by_role("button", name="采用本地稿").click()
        expect(phone.locator(".strict-exam textarea")).to_have_value("离线未确认")
        phone.locator(".strict-exam textarea").fill("一 A，二 C")
        phone.get_by_role("button", name="保存答题稿").click()
        expect(phone.locator(".strict-exam")).to_contain_text("第 4 版")
        expect(phone.locator(".strict-exam pre")).to_have_count(0)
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
        desktop.get_by_label("题号", exact=True).fill("3")
        desktop.get_by_role("button", name="添加答题区").click()
        expect(desktop.locator(".answer-jump")).to_contain_text("空白")
        desktop.locator(".answer-jump").click()
        desktop.keyboard.insert_text("列出两步")
        expect(desktop.locator(".strict-exam")).to_contain_text("已填写 1 题")
        sealed = "一 A，二 C\n【第3题】\n列出两步"
        expect(desktop.locator(".strict-exam textarea")).to_have_value(sealed)
        desktop.get_by_role("button", name="提前交卷").click()
        desktop.get_by_role("button", name="确认交卷").click()
        expect(desktop.locator(".strict-exam")).to_contain_text("已交卷")
        phone.get_by_role("button", name="回查场次").click()
        expect(phone.locator(".strict-exam")).to_contain_text("已交卷")
        expect(phone.locator(".strict-exam textarea")).to_have_value(sealed)
        phone.reload()
        phone.get_by_role("button", name="开始或回查").click()
        expect(phone.locator(".strict-exam pre")).to_have_text("未确认草稿")
        expect(phone.get_by_role("button", name="采用本地稿")).to_have_count(0)
        phone.get_by_role("button", name="清除本地稿").click()
        expect(phone.locator(".strict-exam pre")).to_have_count(0)
        phone.get_by_role("button", name="回看封卷记录").click()
        history = phone.get_by_role("region", name="封卷记录")
        history.get_by_role("button").click()
        expect(history.locator("pre")).to_have_text(sealed)
        expect(history).to_contain_text("只读")
        phone.get_by_role("button", name="收起封卷记录").click()
        expect(history).to_have_count(0)
        assert len(lost) == 1 and len(saves) == 5
        browser.close()
        print(
            "390 自动保存、断网刷新恢复、回执丢失后刷新回查，1366 接管，旧端拒写保留候选，双端同一封卷。"
        )


if __name__ == "__main__":
    main()
