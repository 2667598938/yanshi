"""REV-D04 · 实际构建页面与隔离 API。在另一设备确认暂停和延期，没有作答结算。"""

import os

from check_release_ui import LEARNER, server
from playwright.sync_api import expect, sync_playwright


def main():
    from app.tests.conftest import login
    from app.tests.test_group_v1 import push

    def prepare(client):
        token = login(client, *LEARNER)["access_token"]
        push(
            client,
            {"Authorization": "Bearer " + token},
            [
                {
                    "id": "m",
                    "type": "mistake",
                    "content": "定积分换元",
                    "subjectId": "math",
                    "stage": 0,
                    "history": [],
                    "mastered": 0,
                    "createdAt": 1000,
                    "nextReviewAt": 2000,
                }
            ],
        )

    expect.set_options(timeout=20000)
    with server(prepare) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )

        def open_card(width):
            ctx = browser.new_context(
                base_url=origin,
                reduced_motion="reduce",
                service_workers="block",
                viewport={"width": width, "height": 844},
            )
            ctx.route(
                "**/*",
                lambda r: (
                    r.continue_()
                    if r.request.url.startswith(origin + "/")
                    else r.abort()
                ),
            )
            result = ctx.request.post(
                "/api/v1/auth/login", data={"email": LEARNER[0], "password": LEARNER[1]}
            )
            assert result.ok
            page = ctx.new_page()
            page.add_init_script(
                "sessionStorage.setItem('yanshi:brand-opening:v2','seen')"
            )
            page.goto("/mistakes")
            if width == 390:
                page.get_by_role("button", name="一起复习错题和背诵卡").click()
                page.locator(".queue-row").filter(has_text="定积分换元").click()
            else:
                page.locator(".mk-card").filter(has_text="定积分换元").click()
            return page

        def action(page, name):
            with page.expect_response(
                "**/api/v1/v3/mistakes/schedule", timeout=20000
            ) as reply:
                page.get_by_role("button", name=name, exact=True).click()
            assert reply.value.ok, reply.value.status
            record = reply.value.json()["data"]["record"]
            assert record["stage"] == 0 and not record["history"]
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            return record

        first = open_card(390)
        assert action(first, "暂停复习")["reviewPaused"]
        expect(first.locator(".due-num")).to_contain_text("0 道")
        first.context.close()
        second = open_card(1366)
        expect(second.locator(".due-num")).to_contain_text("0 道")
        assert not action(second, "恢复复习")["reviewPaused"]
        expect(second.locator(".due-num")).to_contain_text("1 道")
        row = action(second, "本轮延期一天")
        assert row["scheduleHistory"][-1]["originalDueAt"] == 2000
        expect(second.locator(".due-num")).to_contain_text("0 道")
        second.reload()
        expect(second.locator(".mk-card")).to_contain_text("定积分换元")
        expect(second.locator(".due-num")).to_contain_text("0 道")
        second.locator(".mk-card").filter(has_text="定积分换元").click()
        assert action(second, "暂停复习")["reviewPaused"]
        second.get_by_text("重新加入复习", exact=True).click()
        second.get_by_role("combobox", name="新周期策略").select_option("custom")
        second.get_by_placeholder("例如 10,45,120").fill("10,45")
        cycle = action(second, "确认开启新周期")
        assert cycle["reviewPolicy"]["minutes"] == [10, 45]
        expect(second.get_by_text("第 2 个周期", exact=False)).to_be_visible()
        print(
            "390 暂停，1366 异端恢复、延期、刷新及新周期 10/45 分钟，原轮次和历史保留"
        )
        browser.close()


if __name__ == "__main__":
    main()
