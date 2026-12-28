"""本机合成卡片、自评、丢回执、到期与刷新。仅在隔离服务推进复习时钟。"""

import os
from unittest.mock import patch

from check_release_ui import LEARNER, server
from playwright.sync_api import expect, sync_playwright


def main():
    from app.modules.study.services import repetition

    expect.set_options(timeout=10000)
    with server() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        ctx = browser.new_context(
            base_url=origin,
            service_workers="block",
            viewport={"width": 320, "height": 568},
            reduced_motion="reduce",
        )
        commands = []

        def route(r):
            if not r.request.url.startswith(origin + "/"):
                return r.abort()
            if r.request.method == "POST" and r.request.url.endswith("/practice"):
                commands.append(r.request.post_data_json["command_id"])
                if len(commands) == 1:
                    assert r.fetch().ok
                    return r.abort("connectionreset")
            r.continue_()

        ctx.route("**/*", route)
        auth = ctx.request.post(
            "/api/v1/auth/login", data={"email": LEARNER[0], "password": LEARNER[1]}
        )
        assert auth.ok
        assert ctx.request.post(
            "/api/v1/v3/cloze-cards/blanks",
            headers={"Authorization": "Bearer " + auth.json()["data"]["access_token"]},
            data={
                "source": "若甲则乙",
                "blanks": [{"start": 1, "end": 2}, {"start": 3, "end": 4}],
            },
        ).ok
        p = ctx.new_page()
        p.set_default_timeout(10000)
        p.add_init_script("sessionStorage.setItem('yanshi:brand-opening:v2','seen')")
        p.goto("/cloze")

        def click(name):
            p.get_by_role("button", name=name, exact=True).click()

        def answer():
            for i, value in enumerate(("甲", "乙"), 1):
                p.get_by_label(f"第 {i} 项作答", exact=True).fill(value)
                p.get_by_label(f"第 {i} 项自评", exact=True).select_option("remembered")

        click("逐项作答")
        box = p.locator(".card-practice")
        expect(box.locator("textarea")).to_have_count(2)
        assert "甲" not in box.inner_text()
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        click("加入固定间隔复习")
        click("确认加入复习")
        expect(box).to_contain_text("下次复习")
        box.get_by_role("button", name="字数提示").nth(1).click()
        expect(box).to_contain_text("共 1 个字符")
        answer()
        click("记录自由练习")
        expect(box.get_by_role("alert")).to_contain_text("回查")
        click("回查记录")
        expect(box).to_contain_text("上次自由练习 · 未用辅助且自评记得 1 / 2 项")
        assert len(commands) == 1
        p.set_viewport_size({"width": 1366, "height": 900})
        with patch.object(
            repetition, "now_ms", return_value=repetition.now_ms() + 360000
        ):
            p.goto("/mistakes")
            click("一起复习错题和背诵卡")
            row = p.locator(".queue-row").filter(has_text="背诵卡")
            expect(row).to_have_count(1)
            assert "甲" not in row.inner_text()
            row.click()
            expect(box.get_by_role("button", name="提交到期复习")).to_be_visible()
            answer()
            click("提交到期复习")
            expect(box).to_contain_text("已推进一轮")
            click("返回并刷新到期列表")
            expect(p.locator(".queue-summary")).to_contain_text("当前没有到期")
            p.goto("/cloze")
            click("逐项作答")
            expect(box).to_contain_text("上次到期复习 · 未用辅助且自评记得 2 / 2 项")
            expect(box.get_by_role("button", name="提交到期复习")).to_have_count(0)
            assert len(set(commands)) == len(commands) == 2
        with patch.object(
            repetition, "now_ms", return_value=repetition.now_ms() + 37 * 60000
        ):
            p.reload()
            click("逐项作答")
            expect(box.get_by_role("button", name="提交到期复习")).to_be_visible()
            box.get_by_role("button", name="字数提示").first.click()
            expect(box).to_contain_text("共 1 个字符")
            p.reload()
            click("逐项作答")
            expect(box).to_contain_text("本轮使用提示")
            assert "甲" not in box.inner_text()
            answer()
            click("提交到期复习")
            expect(box).to_contain_text("上次到期复习 · 未用辅助且自评记得 1 / 2 项")
            expect(box).not_to_contain_text("已推进一轮")
            assert len(set(commands)) == len(commands) == 3
        with patch.object(
            repetition, "now_ms", return_value=repetition.now_ms() + 43 * 60000
        ):
            p.reload()
            click("揭示答案")
            expect(p.locator(".cloze-meta").first).to_contain_text("甲 / 乙")
            p.reload()
            click("逐项作答")
            expect(box.get_by_text("本轮已揭示", exact=False)).to_have_count(2)
            assert "甲" not in box.inner_text()
            answer()
            click("提交到期复习")
            expect(box).to_contain_text("上次到期复习 · 未用辅助且自评记得 0 / 2 项")
            expect(box).not_to_contain_text("已推进一轮")
            assert len(set(commands)) == len(commands) == 4
        assert ctx.request.post(
            "/api/v1/v3/cloze-cards",
            headers={"Authorization": "Bearer " + auth.json()["data"]["access_token"]},
            data={"front": "验证自定义周期", "answer": "合成答案"},
        ).ok
        p.set_viewport_size({"width": 320, "height": 568})
        p.reload()

        def open_custom():
            p.get_by_text("验证自定义周期", exact=True).locator(
                "xpath=ancestor::*[.//button[normalize-space()='逐项作答']][1]"
            ).get_by_role("button", name="逐项作答").click()

        open_custom()
        box.get_by_label("本版复习策略").select_option("custom")
        box.get_by_label("自定义间隔分钟数").fill("2，9")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        click("加入自定义复习")
        click("确认加入复习")
        expect(box).to_contain_text("自定义 · 版本 1")
        p.reload()
        open_custom()
        expect(box).to_contain_text("2、9 分钟")
        click("暂停复习")
        click("确认暂停")
        expect(box).to_contain_text("已暂停")
        p.reload()
        open_custom()
        expect(box).to_contain_text("已暂停")
        click("恢复复习")
        click("确认恢复")
        expect(box).to_contain_text("下次复习")
        click("延期一天")
        click("确认延期")
        expect(box).to_contain_text("本轮原定")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        p.reload()
        open_custom()
        expect(box).to_contain_text("本轮原定")
        expect(box).to_contain_text("2、9 分钟")
        # 按延期后的两次到期时间结算，确认从完成状态重开时不会带入此前的揭示。
        base = repetition.now_ms() + 86400000
        for minutes in (3, 13):
            with patch.object(
                repetition, "now_ms", return_value=base + minutes * 60000
            ):
                p.reload()
                open_custom()
                expect(box).to_contain_text("本轮已到期")
                box.get_by_label("第 1 项作答", exact=True).fill("合成答案")
                box.get_by_label("第 1 项自评", exact=True).select_option("remembered")
                click("提交到期复习")
                expect(box).to_contain_text(
                    "下次复习" if minutes == 3 else "本周期已结束"
                )
        with patch.object(repetition, "now_ms", return_value=base + 14 * 60000):
            box.get_by_role("button", name="揭示本项").click()
            expect(box).to_contain_text("参考答案 · 合成答案")
            click("重新加入固定间隔复习")
            click("确认重新加入")
            expect(box).to_contain_text("第 2 个周期")
            expect(box).not_to_contain_text("参考答案 · 合成答案")
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        with patch.object(repetition, "now_ms", return_value=base + 20 * 60000):
            p.reload()
            open_custom()
            expect(box).to_contain_text("第 2 个周期")
            expect(box).to_contain_text("本轮已到期")
            expect(box).to_contain_text("上次到期复习 · 未用辅助且自评记得 1 / 1 项")
            expect(box).not_to_contain_text("本轮已揭示")
        browser.close()
        print(
            "320×568 自定义间隔暂停、恢复、延期、完成后重新加入固定周期及刷新回读，"
            "逐项作答、提示、自由练习丢回执回查，1366 受控时钟到期结算、"
            "逐空提示与整卡揭示刷新后分别按 1 / 2 和 0 / 2 结算。"
        )


if __name__ == "__main__":
    main()
