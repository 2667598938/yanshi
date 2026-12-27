"""真实构建与本机合成 API。两套独立 Chromium 上下文，不访问外网。"""

import os

from check_release_ui import server
from playwright.sync_api import expect, sync_playwright


def main():
    from app.models import User
    from app.tests.test_group_v1 import push
    from app.tests.test_room_sharing import account, admin, join, room

    fixture = {}

    def prepare(client):
        auth = admin(client)
        uid, owner = account(client, auth, 41)
        peer_id, viewer = account(client, auth, 42)
        group = room(client, owner)
        push(
            client, owner, [{"id": "earlier", "type": "task", "title": "加入前的记录"}]
        )
        join(client, viewer, group)
        with client.app.state.session_factory() as db:
            for key in [uid, peer_id]:
                db.get(User, key).onboarding_state = "skipped"
            db.commit()
        fixture.update(rid=group["id"], owner=uid, client=client, headers=owner)

    with server(prepare) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        errors = []

        def learner(n, width):
            ctx = browser.new_context(
                base_url=origin,
                viewport={"width": width, "height": 740},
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
                "/api/v1/auth/login",
                data={"email": f"circle-{n}@test.com", "password": "Circle2026!"},
            ).ok
            page = ctx.new_page()
            page.add_init_script(
                "sessionStorage.setItem('yanshi:brand-opening:v2','seen')"
            )
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on(
                "response",
                lambda r: errors.append(r.status) if r.status >= 500 else None,
            )
            page.set_default_timeout(9000)
            return page

        a, b = learner(41, 390), learner(42, 1280)
        target = f"/rooms/{fixture['rid']}"

        def click(page, label):
            page.get_by_role("button", name=label, exact=True).click()

        try:
            a.goto(target)
            click(a, "我的共享设置")
            title = a.get_by_role("checkbox", name="任务标题")
            expect(title).not_to_be_checked()
            for width in (320, 360, 390, 430, 768, 1024, 1280, 1366, 1920):
                a.set_viewport_size(
                    {"width": width, "height": 568 if width == 320 else 820}
                )
                title.check()
                expect(a.get_by_text("共享预览", exact=False)).to_contain_text(
                    "任务标题"
                )
                title.uncheck()
                assert a.evaluate(
                    "document.documentElement.scrollWidth<=innerWidth+1"
                ), width
                print("通过", width, flush=True)
            a.set_viewport_size({"width": 390, "height": 844})
            title.check()
            click(a, "确认共享范围")
            a.get_by_test_id("confirm-cancel").click()
            a.reload()
            click(a, "我的共享设置")
            expect(title).not_to_be_checked()
            title.check()
            click(a, "确认共享范围")
            a.get_by_test_id("confirm-ok").click()
            expect(a.get_by_text("已保存本房间的共享设置")).to_be_visible()
            a.reload()
            click(a, "我的共享设置")
            expect(title).to_be_checked()
            push(
                fixture["client"],
                fixture["headers"],
                [
                    {
                        "id": "current",
                        "type": "task",
                        "title": "授权后的学习安排",
                        "estimatedMin": 37,
                    }
                ],
            )
            b.goto(target)
            b.get_by_text("查看成员授权的学习记录").click()
            b.get_by_role("button", name="好友41").click()
            expect(b.get_by_text("授权后的学习安排")).to_be_visible()
            expect(b.get_by_text("加入前的记录")).to_have_count(0)
            expect(b.get_by_text("预计37分钟")).to_have_count(0)
            b.context.set_offline(True)
            expect(b.get_by_text("授权后的学习安排")).to_have_count(0)
            expect(b.get_by_text("连接已断开", exact=False)).to_be_visible()
            b.context.set_offline(False)
            expect(b.get_by_text("授权后的学习安排")).to_be_visible()
            print("断网立即清空，重连后按当前授权重新读取", flush=True)
            b.evaluate("""() => {
                window.lateVisible = false
                new MutationObserver(() => {
                    if (document.body.innerText.includes('迟到的合成任务')) window.lateVisible = true
                }).observe(document.body, {subtree:true, childList:true, characterData:true})
            }""")
            delayed = []

            def intercept(route):
                response = route.fetch()
                if not delayed and "迟到的合成任务" in response.text():
                    delayed.append(True)
                    click(a, "撤回全部详情")
                    a.get_by_test_id("confirm-ok").click()
                    expect(a.get_by_text("已撤回本房间的学习详情授权")).to_be_visible()
                route.fulfill(response=response)

            b.route("**/learning/changes?*", intercept)
            push(
                fixture["client"],
                fixture["headers"],
                [{"id": "late", "type": "task", "title": "迟到的合成任务"}],
            )
            expect(b.get_by_text("授权后的学习安排")).to_have_count(0, timeout=9000)
            assert delayed and not b.evaluate("window.lateVisible")
            print("撤权前生成的迟到增量未进入页面")
            b.reload()
            b.get_by_role("button", name="好友41").click()
            expect(b.get_by_text("授权后的学习安排")).to_have_count(0)
            assert not errors, errors
            print("双账号授权、取消、刷新、撤回及缓存失效通过")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
