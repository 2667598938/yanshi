"""合成只读后台与学员模板更新。只允许本地隔离应用请求。"""

import os
from copy import deepcopy
from unittest.mock import patch

from check_release_ui import ADMIN, LEARNER, _workspace, server
from playwright.sync_api import expect, sync_playwright


def main():
    from app.config import WorkspaceOperator
    from app.models import User
    from app.modules.study.routes import schedule
    from app.tests.conftest import workspace_proof

    state = {}

    def prepare(client):
        state["factory"] = client.app.state.session_factory
        state["settings"] = client.app.state.settings
        with client.app.state.session_factory.begin() as db:
            db.query(User).filter_by(email=LEARNER[0]).one().exam_date = "2028-12-23"

    copies = deepcopy(schedule.SCHEDULE_TEMPLATES)
    with (
        patch.object(schedule, "SCHEDULE_TEMPLATES", copies),
        server(prepare) as origin,
        sync_playwright() as pw,
    ):
        settings = state["settings"]
        settings.workspace_operators = [
            WorkspaceOperator(
                admin_id=1,
                subject=settings.workspace_subject,
                password_hash=settings.workspace_password_hash,
                totp_secret=settings.workspace_totp_secret,
                access="overview",
            )
        ]
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )

        def login(account, page_path):
            ctx = browser.new_context(
                base_url=origin,
                viewport={"width": 390, "height": 844},
                service_workers="block",
                reduced_motion="reduce",
            )
            ctx.route(
                "**/*",
                lambda r: (
                    r.continue_()
                    if r.request.url.startswith(origin + "/")
                    else r.abort()
                ),
            )
            assert ctx.request.post(
                "/api/v1/auth/login", data={"email": account[0], "password": account[1]}
            ).ok
            page = ctx.new_page()
            page.set_default_timeout(20000)
            page.add_init_script(
                "sessionStorage.setItem('yanshi:brand-opening:v2','seen')"
            )
            page.goto(page_path)
            return page

        expect.set_options(timeout=20000)
        staff = login(ADMIN, "/admin/commerce")
        for _ in range(2):
            proof = workspace_proof(_workspace[origin])
            for label, field in [
                ("后台账号", "subject"),
                ("后台密码", "password"),
                ("后台动态口令", "otp"),
            ]:
                staff.get_by_label(label, exact=True).fill(proof[field])
            with staff.expect_response("**/api/v1/owner/workspace-session") as reply:
                staff.get_by_role("button", name="验证并进入后台").click()
            if reply.value.ok:
                break
        expect(staff.get_by_label("后台只读概览")).to_be_visible()
        expect(staff.get_by_text("仅看待核对权益")).to_have_count(0)
        settings.workspace_operators = []
        staff.reload()
        expect(staff.get_by_role("heading", name="验证后台身份")).to_be_visible()
        staff.context.close()
        page = login(LEARNER, "/settings/time-nodes")
        card = page.locator(".tn-tpl").first
        expect(card).to_contain_text("版本 1")

        def apply():
            with page.expect_response(
                "**/schedule-templates/foundation/apply"
            ) as result:
                card.get_by_role("button", name="应用模板").click()
            return result.value

        expect(card).to_contain_text("2027-12-24")
        with state["factory"].begin() as db:
            db.query(User).filter_by(email=LEARNER[0]).one().exam_date = "2029-12-22"
        assert apply().status == 409
        expect(card).to_contain_text("2028-12-22")
        lost = []

        def lose_response(route):
            first = route.fetch()
            assert first.ok and first.json()["data"]["created"] == 5
            assert first.json()["data"]["nodes"][0]["target_date"] == "2028-12-22"
            lost.append(route.request.post_data_json["operation_id"])
            route.abort("connectionreset")

        page.route("**/schedule-templates/foundation/apply", lose_response, times=1)
        card.get_by_role("button", name="应用模板").click()
        expect(page.get_by_text("结果未确认", exact=False)).to_be_visible()
        # 另一独立会话无首端操作号，可直接回查，不必再次提交。
        other = login(LEARNER, "/settings/time-nodes")
        saved = other.locator(".tn-tpl").first.locator("li").filter(has_text="已保存")
        expect(saved).to_have_count(5)
        assert other.evaluate(
            "Object.keys(sessionStorage).every(k => !k.startsWith('yanshi:template:'))"
        )
        other.context.close()
        page.reload()
        expect(card).to_contain_text("2028-12-22")
        # 回放会刷新节点和模板。等首端完整取得旧版，再模拟服务端发布新版。
        with page.expect_response("**/api/v1/v3/schedule-templates") as refresh:
            replay = apply()
        assert refresh.value.ok and refresh.value.json()["data"][0]["version"] == 1
        expect(card.get_by_role("button", name="应用模板")).to_be_enabled()
        assert replay.ok and replay.request.post_data_json["operation_id"] == lost[0]
        assert replay.json()["data"]["replayed"] and replay.json()["data"]["nodes"] == []
        assert replay.json()["data"]["created"] == 5
        old = copies[0]["items"][0]["title"]
        copies[0]["version"] = 2
        copies[0]["items"][0]["title"] = "新版节点"
        assert apply().status == 409
        expect(card).to_contain_text("版本 2")
        assert apply().json()["data"]["created"] == 5
        expect(page.locator(".tn-list")).to_contain_text(old)
        expect(page.locator(".tn-list")).to_contain_text("新版节点")
        assert apply().json()["data"]["created"] == 0
        browser.close()
        print(
            "后台概览只读，撤权刷新回到验证页。考试日期变化 409、模板 V1 丢回执刷新重试、旧请求 409、V2 新旧并存，重复采纳无新增。"
        )


if __name__ == "__main__":
    main()
