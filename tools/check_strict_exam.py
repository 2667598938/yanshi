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
        scores = []

        def route_request(route):
            req = route.request
            if not req.url.startswith(origin + "/"):
                return route.abort()
            if req.url.endswith("/scores") and req.method == "POST":
                scores.append(req.post_data_json["command_id"])
                if len(scores) == 1:
                    assert route.fetch().ok
                    return route.abort("connectionreset")
                return route.continue_()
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
        assert not phone.evaluate("document.hidden")
        expect(phone.locator(".strict-exam")).to_contain_text("已交卷", timeout=35000)
        expect(phone.locator(".strict-exam textarea")).to_have_value(sealed)
        expect(phone.locator(".strict-exam pre")).to_have_text("未确认草稿")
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
        # 仅核对独立题号的小计，丢回执后回查，新增自评版不得改写封卷。
        history.get_by_role("button", name="逐题自评").click()
        expect(history).to_contain_text("本人手动自评")
        history.get_by_label("第 3 题满分").fill("5")
        points = history.get_by_label("第 3 题自评分")
        points.fill("5.5")
        confirm = history.get_by_role("button", name="确认保存自评")
        expect(confirm).to_be_disabled()
        points.fill("3.5")
        confirm_dialog = phone.get_by_role("button", name="确认自评", exact=True)
        confirm.click()
        confirm_dialog.click()
        expect(history.get_by_role("alert")).to_contain_text("回查")
        history.get_by_role("button", name="回查自评").click()
        expect(history).to_contain_text("自评第 1 版 · 3.5 / 5")
        points.fill("4")
        confirm.click()
        confirm_dialog.click()
        expect(history).to_contain_text("自评第 2 版 · 4 / 5")
        expect(history.locator("pre")).to_have_text(sealed)
        assert len(set(scores)) == len(scores) == 2
        assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        desktop.get_by_role("button", name="回看封卷记录").click()
        previous = desktop.get_by_role("region", name="封卷记录")
        previous.get_by_role("button").click()
        previous.get_by_role("button", name="逐题自评").click()
        expect(previous).to_contain_text("自评第 1 版 · 3.5 / 5")
        expect(previous).to_contain_text("自评第 2 版 · 4 / 5")
        expect(previous.locator("pre")).to_have_text(sealed)
        phone.get_by_role("button", name="收起封卷记录").click()
        expect(history).to_have_count(0)
        assert len(lost) == 1 and len(saves) == 5
        # 另一场明确选择单选规则。本人输入答案键，核对错误项、规则来源及另端持久化。
        phone.get_by_placeholder("例如：数学").fill("英语")
        phone.get_by_role("button", name="确认开始严格模考").click()
        answer = "【第1题】\nb\n【第2题】\n推导过程"
        phone.get_by_label("答题稿", exact=True).fill(answer)
        phone.get_by_role("button", name="提前交卷").click()
        phone.get_by_role("button", name="确认交卷").click()
        phone.get_by_role("button", name="回看封卷记录").click()
        history.get_by_role("button").filter(has_text="英语").click()
        history.get_by_role("button", name="逐题自评").click()
        history.get_by_label("第 1 题评分方式").select_option("single_exact_v1")
        history.get_by_label("第 1 题满分").fill("1.25")
        history.get_by_label("第 2 题满分").fill("1")
        history.get_by_label("第 2 题自评分").fill("0.25")
        expect(confirm).to_be_disabled()
        key = history.get_by_label("第 1 题答案键")
        key.fill("A")
        expect(history).to_contain_text("分项小计 0.25 / 2.25")
        key.fill("b")
        expect(history).to_contain_text("分项小计 1.5 / 2.25")
        confirm.click()
        confirm_dialog.click()
        expect(history).to_contain_text("自评第 1 版 · 1.5 / 2.25")
        assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        desktop.reload()
        desktop.get_by_role("button", name="开始或回查").click()
        desktop.get_by_role("button", name="回看封卷记录").click()
        previous.get_by_role("button").filter(has_text="英语").click()
        previous.get_by_role("button", name="逐题自评").click()
        previous.locator("summary").click()
        expect(previous.locator("details")).to_contain_text(
            "作答 B · 本人提供的答案键 B"
        )
        expect(previous.get_by_label("第 1 题答案键")).to_have_value("B")
        expect(previous.locator("pre")).to_have_text(answer)
        assert len(set(scores)) == len(scores) == 3
        expect(previous.locator("details")).to_contain_text("封卷原文 · 推导过程")
        # 手机修正本人答案键。桌面回查须显式选择，不把旧键静默用于新版。
        key.fill("C")
        confirm.click()
        confirm_dialog.click()
        expect(history).to_contain_text("自评第 2 版 · 0.25 / 2.25")
        previous.get_by_role("button", name="回查自评").click()
        expect(previous.get_by_role("alert")).to_contain_text("已查到新版自评")
        expect(previous.get_by_role("button", name="确认保存自评")).to_be_disabled()
        desktop_key = previous.get_by_label("第 1 题答案键")
        expect(desktop_key).to_have_value("B")
        previous.get_by_role("button", name="载入最新自评").click()
        expect(desktop_key).to_have_value("C")
        expect(previous.locator("details[open]")).to_contain_text("本人提供的答案键 B")
        previous.locator("summary").filter(has_text="自评第 2 版").click()
        expect(previous.locator("details[open]")).to_contain_text("本人提供的答案键 C")
        expect(previous.locator("pre")).to_have_text(answer)
        assert len(set(scores)) == len(scores) == 4
        print("本人指定单选键和规则、封卷原文、历史分项与异端改键回查通过。")
        browser.close()
        print(
            "390 自动保存、断网刷新恢复、回执丢失后刷新回查，1366 接管，旧端拒写保留候选，手机宽度的前台页面自动显示异端封卷，自评丢回执回查与两版分项小计一致。"
        )


if __name__ == "__main__":
    main()
