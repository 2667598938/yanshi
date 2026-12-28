"""私人原文、多空卡和历史版本，使用隔离的本机浏览器。"""

import os

from check_release_ui import LEARNER, server
from playwright.sync_api import expect, sync_playwright


def choose(el, start, end):
    el.focus()
    el.evaluate(
        "(el,a) => { el.setSelectionRange(a[0], a[1]);el.dispatchEvent(new Event('select')) }",
        [start, end],
    )


def main():
    expect.set_options(timeout=15000)
    with server() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        ctx = browser.new_context(
            base_url=origin,
            service_workers="block",
            reduced_motion="reduce",
            viewport={"width": 390, "height": 844},
        )
        ctx.route(
            "**/*",
            lambda r: (
                r.continue_() if r.request.url.startswith(origin + "/") else r.abort()
            ),
        )
        login = ctx.request.post(
            "/api/v1/auth/login", data={"email": LEARNER[0], "password": LEARNER[1]}
        )
        assert login.ok
        p = ctx.new_page()
        p.set_default_timeout(15000)
        p.add_init_script("sessionStorage.setItem('yanshi:brand-opening:v2','seen')")

        def click(label):
            p.get_by_role("button", name=label, exact=True).click()

        from app.tests.test_sync import op_id, task

        assert ctx.request.post(
            "/api/v1/sync/commands",
            headers={"Authorization": "Bearer " + login.json()["data"]["access_token"]},
            data={
                "operationId": op_id(),
                "changes": [
                    {"id": "link-me", "expectedRevision": 0, "record": task("link-me")}
                ],
            },
        ).ok
        p.goto("/resources")
        click("我的私人文本")
        p.get_by_placeholder("私人文本标题").fill("极限定义")
        text = "📖极限存在，当且仅当左右极限相等。"
        p.get_by_placeholder("粘贴需要阅读的文字").fill(text)
        click("保存私人文本")
        original = p.get_by_label("资料原文")
        expect(original).to_have_value(text)
        choose(original, 2, 4)
        click("选择关联任务或错题")
        p.get_by_label("最近同步的任务或错题").select_option("link-me")
        click("关联所选文字")
        expect(p.locator(".notebook li")).to_contain_text("关联 · 极限")
        click("移除标注")
        expect(p.locator(".notebook li")).to_have_count(0)
        choose(original, 2, 6)
        p.get_by_placeholder("输入批注").fill("原文是第一版")
        click("保存批注")
        expect(p.locator(".notebook li")).to_contain_text("批注 · 极限")
        click("编辑为新版")
        p.get_by_placeholder("粘贴需要阅读的文字").fill("前言" + text)
        click("保存新版")
        expect(original).to_have_value("前言" + text)
        expect(p.locator(".notebook li")).to_have_count(0)
        click("上一版")
        expect(p.locator(".notebook li")).to_contain_text("原文是第一版")
        click("复制到最新版")
        click("确认复制")
        expect(original).to_have_value("前言" + text)
        expect(p.locator(".notebook li")).to_contain_text("批注 · 极限存在")
        click("上一版")
        expect(original).to_have_value(text)
        expect(p.locator(".notebook li")).to_contain_text("原文是第一版")
        # 新版重复引文不预选第一处，必须手动定位并二次确认。
        click("下一版")
        click("编辑为新版")
        newest = "📖极限存在，另证极限存在。"
        p.get_by_placeholder("粘贴需要阅读的文字").fill(newest)
        click("保存新版")
        expect(original).to_have_value(newest)
        click("上一版")
        click("复制到最新版")
        target = p.get_by_label("新版原文选区")
        expect(target).to_be_visible()
        choose(target, 2, 4)
        confirm = p.get_by_role("button", name="复制到此选区")
        expect(confirm).to_be_disabled()
        choose(target, 9, 13)
        expect(confirm).to_be_enabled()
        confirm.click()
        click("确认复制")
        expect(original).to_have_value(newest)
        expect(target).to_have_count(0)
        p.locator(".notebook li button").first.click()
        assert original.evaluate("el => [el.selectionStart, el.selectionEnd]") == [
            9,
            13,
        ]
        p.goto("/cloze")
        click("用原文制作多空卡")
        source = p.get_by_label("制卡原文")
        source.fill(text)
        for a, b in [(2, 4), (4, 6)]:
            choose(source, a, b)
            click("设为空位")
        click("保存多空卡")
        expect(p.locator(".cloze-front").first).to_contain_text("〔1〕〔2〕")
        expect(p.locator(".cloze-meta").first).not_to_contain_text("极限 / 存在")
        click("揭示答案")
        expect(p.locator(".cloze-meta").first).to_contain_text("极限 / 存在")
        p.set_viewport_size({"width": 1366, "height": 900})
        click("查看版本 · 1")
        source.fill(text + "复查")
        choose(source, 2, 4)
        click("设为空位")
        click("保存卡片新版")
        click("查看版本 · 2")
        click("上一版")
        expect(source).to_have_value(text)
        expect(source).not_to_be_editable()
        from app.tests.test_passage_pdf import pdf_bytes

        p.set_viewport_size({"width": 320, "height": 640})
        p.goto("/resources")
        click("我的私人文本")
        p.get_by_placeholder("私人文本标题").fill("页码验证")
        p.get_by_text("从 PDF 导入文字与页码", exact=True).click()
        first = "Same\n" * 28 + "Same"
        start = len(first) + 2
        source_file = {
            "name": "pages.pdf",
            "mimeType": "application/pdf",
            "buffer": pdf_bytes(first, "", "Same", "End"),
        }
        p.get_by_label("选择私人 PDF").set_input_files(source_file)
        click("导入私人 PDF")
        expect(original).to_have_value(first + "\n\nSame\nEnd")
        pdf = p.get_by_label("跳转 PDF 原页")
        pdf.select_option("2")
        expect(p.get_by_text("本页未提取到文字", exact=True)).to_be_visible()
        pdf.select_option("3")
        assert original.evaluate("el => [el.selectionStart, el.selectionEnd]") == [
            start,
            start + 4,
        ]

        # 选区正确还不够，长文回跳后必须能看到尾页。
        def at_end():
            return original.evaluate(
                "el => el.scrollTop > 0 && el.scrollTop + el.clientHeight >= el.scrollHeight - 2"
            )

        assert at_end(), "跳页后阅读框仍未滚至尾页"
        pdf.select_option("1")
        assert original.evaluate("el => el.scrollTop") == 0
        choose(original, start, start + 8)
        click("添加书签")
        expect(p.locator(".notebook li")).to_contain_text("第 3 至 4 页")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        p.reload()
        click("我的私人文本")
        p.get_by_label("我的文本", exact=True).select_option(label="页码验证")
        p.locator(".notebook li button").first.click()
        assert original.evaluate("el => [el.selectionStart, el.selectionEnd]") == [
            start,
            start + 8,
        ]
        assert at_end(), "书签回跳后阅读框仍未滚至尾页"
        requests = []
        p.on("request", lambda request: requests.append(request.url))
        p.get_by_text("核对本地 PDF 原件", exact=True).click()
        verify = p.get_by_label("选择本地 PDF 核对")
        verify.set_input_files({**source_file, "buffer": pdf_bytes("Other")})
        expect(p.get_by_text("与第 1 版原件不一致", exact=True)).to_be_visible()
        verify.set_input_files(source_file)
        expect(p.get_by_text("与第 1 版原件一致", exact=True)).to_be_visible()
        expect(verify).to_have_value("")
        assert not any("/v3/passages" in url for url in requests)
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        browser.close()
        print(
            "320 PDF 本地核对、空页、长文跳页及跨页书签重载，390 码点选区批注、换版保留及重选重复引文，多空初始隐藏、揭示，1366 改版后只读历史。"
        )


if __name__ == "__main__":
    main()
