"""构建 web 后在隔离 Chromium 验证错因、全局寄语、消息补读和运营时段。"""

import os
from datetime import datetime
from urllib.parse import urlsplit

from check_release_ui import ADMIN, LEARNER, server, unlock
from playwright.sync_api import expect, sync_playwright


def main():
    from app.models import Message, User

    env = {}

    def prepare(client):
        env["factory"] = client.app.state.session_factory
        with env["factory"]() as db:
            user = db.query(User).filter_by(email=LEARNER[0]).one()
            db.add(Message(user_id=user.id, title="恢复补读验证", content="隔离消息"))
            db.commit()

    with server(prepare) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )

        def start(actor):
            c = browser.new_context(
                base_url=origin,
                timezone_id="Asia/Shanghai",
                viewport={"width": 360, "height": 740},
                reduced_motion="reduce",
                service_workers="block",
            )
            c.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(origin + "/")
                    else route.abort()
                ),
            )
            login = c.request.post(
                "/api/v1/auth/login", data={"email": actor[0], "password": actor[1]}
            )
            assert login.ok
            if actor == ADMIN:
                unlock(c, origin, login)
            env["headers"] = {
                "Authorization": "Bearer " + login.json()["data"]["access_token"]
            }
            page = c.new_page()
            page.set_default_timeout(10000)
            page.add_init_script(
                "sessionStorage.setItem('yanshi:brand-opening:v2','seen')"
            )
            return page

        def button(page, text):
            return page.get_by_role("button", name=text, exact=True)

        try:
            page = start(LEARNER)
            page.goto("/settings/time-nodes")
            page.locator(".tn-motto-input").fill("隔离验证全局寄语")
            button(page, "保存寄语").click()
            expect(page.get_by_text("个人寄语已保存", exact=True)).to_be_visible()
            page.goto("/")
            expect(page.locator(".personal-motto")).to_have_text("隔离验证全局寄语")
            page.reload()
            expect(page.locator(".personal-motto")).to_have_text("隔离验证全局寄语")
            with env["factory"]() as db:
                assert (
                    db.query(User).filter_by(email=LEARNER[0]).one().custom_motto
                    == "隔离验证全局寄语"
                )
            print("A20 输入、保存、首页刷新及数据库核对通过", flush=True)
            page.goto("/error-types")
            expect(page.get_by_text("还没有自定义类型")).to_be_visible()
            page.get_by_placeholder("如：单位换算").fill("隔离新错因")
            with page.expect_response(
                lambda r: r.request.method == "POST" and "error-types" in r.url
            ) as saved:
                button(page, "添加").click()
            assert saved.value.ok
            expect(page.get_by_text("隔离新错因", exact=True)).to_be_visible()
            page.route(
                "**/api/v1/mistake/error-types",
                lambda route: route.abort("internetdisconnected"),
            )
            page.goto("/mistake/edit")
            expect(page.get_by_text("当前使用上次同步的错因")).to_be_visible()
            option = button(page, "隔离新错因")
            option.click()
            assert "active" in option.get_attribute("class")
            page.goto("/error-types")
            retry = button(page, "重新读取类型")
            expect(retry).to_be_visible()
            expect(button(page, "添加")).to_be_disabled()
            page.unroute("**/api/v1/mistake/error-types")
            retry.click()
            expect(button(page, "添加")).to_be_enabled()
            expect(page.get_by_text("隔离新错因", exact=True)).to_be_visible()
            print("A19 自定义、服务不可达、重进编辑页及选中通过", flush=True)
            calls = []
            pending = []
            observed_error = False

            def fail_once(route):
                if urlsplit(route.request.url).path != "/api/v1/messages":
                    return route.continue_()
                calls.append(1)
                if len(calls) == 1:
                    return route.fulfill(
                        status=503, json={"code": 503, "message": "合成临时故障"}
                    )
                # 实时事件可能立即补读。先让断言看见失败提示，再放行真实响应。
                if not observed_error:
                    pending.append(route)
                    return
                return route.continue_()

            page.route("**/api/v1/messages?*", fail_once)
            page.goto("/messages")
            expect(button(page, "重新加载消息")).to_be_visible()
            observed_error = True
            for waiting in pending:
                waiting.continue_()
            expect(page.get_by_text("恢复补读验证", exact=True)).to_be_visible(
                timeout=9500
            )
            assert len(calls) >= 2
            print("A28 首次 503，未手动重试，重新获取真实 API 响应通过", flush=True)
            page.context.close()
            page = start(ADMIN)
            url = "/api/v1/admin/operation/contacts"
            data = {
                "name": "隔离客服",
                "channel": "wechat",
                "category": "official_customer",
                "placements": ["support"],
                "account": "fixture",
                "starts_at": "2027-01-01T23:15:30Z",
                "ends_at": "2027-02-01T10:00:00Z",
            }
            created = page.request.post(url, data=data, headers=env["headers"])
            assert created.ok, created.status
            page.goto("/admin/contacts")
            page.locator('[title="编辑"]').first.click()
            inputs = page.locator('input[type="datetime-local"]')
            expect(inputs.first).to_have_value("2027-01-02T07:15")
            with page.expect_response(
                lambda r: r.request.method == "PATCH" and url in r.url
            ) as res:
                page.locator(".form-actions .primary").click()
            assert res.value.ok
            after = next(
                v
                for v in page.request.get(url, headers=env["headers"]).json()["data"]
                if v["name"] == data["name"]
            )
            assert datetime.fromisoformat(after["starts_at"]) == datetime.fromisoformat(
                data["starts_at"]
            )
            print("A31 UTC+8 跨日回显、实际 PATCH 与秒值回读通过", flush=True)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
