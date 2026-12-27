"""隔离验收 L6 录分、L8 分页和 L5 本机错题入口。先构建 web。"""

import os
import sys
from pathlib import Path

from check_release_ui import LEARNER, server
from playwright.sync_api import expect, sync_playwright

from app.tests.conftest import login
from app.tests.test_group_v1 import push
from app.tests.test_room import session_record


def prepare(client):
    headers = {"Authorization": "Bearer " + login(client, *LEARNER)["access_token"]}
    session = dict(
        session_record("mock-link", 9300), plannedMin=180, learningContent="2025 年真题模考"
    )
    questions = [
        dict(id=f"q{i}", type="mistake", subjectId="math", chapter="换元", content=f"合成题{i}")
        for i in range(6)
    ]
    push(client, headers, [session, *questions])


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
            page.goto("/papers?mode=mock&subjectId=math&paperYear=2025&mockSessionId=mock-link&elapsed=1")
            page.get_by_label("关联本次模考").check()
            page.get_by_placeholder("例如：120").fill("109")
            page.locator("details.extras summary").click()
            page.get_by_label("薄弱知识点").fill("换元")
            with page.expect_response(
                lambda r: r.request.method == "POST" and r.url.endswith("/paper-scores")
            ) as saved:
                page.get_by_role("button", name="保存得分").click()
            row = saved.value.json()["data"]
            assert row["mock_session_id"] == "mock-link" and row["elapsed_min"] == 155
            expect(page.get_by_text("录分时净用时 155 分钟", exact=False)).to_be_visible()
            expect(page.get_by_label("关联本次模考")).to_have_count(0)
            print("L6 已核对 9300 秒计时与 155 分钟录分快照")
            page.get_by_label("核对薄弱章节").click()
            panel = page.locator(".weak-review")
            expect(panel).to_contain_text("109 分")
            expect(panel).to_contain_text("未掌握 6 道")
            if len(sys.argv) > 1:
                expect(page.get_by_text("得分已记录", exact=True)).to_be_hidden()
                panel.evaluate("el => el.scrollIntoView({ block: 'center' })")
                panel.screenshot(path=Path(sys.argv[1]) / "360-weak-chapter.png")
            page.get_by_label("下一页依据").click()
            question = panel.get_by_text("查看错题 6", exact=False)
            expect(question).to_be_visible()
            assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
            question.click()
            page.wait_for_url("**/mistake/edit?id=q5")
            expect(page.locator('textarea').first).to_have_value("合成题5")
            print("L8 第二页定位第六道错题，L5 已打开对应本人题面")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
