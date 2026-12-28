"""合成管理员真实发起一次续期。丢弃服务器确认，核对同键重试与刷新。"""

import os

from check_release_ui import ADMIN, server, unlock
from playwright.sync_api import expect, sync_playwright


def main():
    from app.models import Audit, EmailJob, Message, User
    from app.models.account import VipAdjustmentReceipt

    fixture = {}

    def prepare(client):
        fixture["factory"] = client.app.state.session_factory

    with server(prepare) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        ctx = browser.new_context(
            base_url=origin,
            service_workers="block",
            reduced_motion="reduce",
            viewport={"width": 390, "height": 844},
        )
        login = ctx.request.post(
            "/api/v1/auth/login", data={"email": ADMIN[0], "password": ADMIN[1]}
        )
        assert login.ok
        unlock(ctx, origin, login)
        keys = []

        def transport(route):
            req = route.request
            if not req.url.startswith(origin + "/"):
                return route.abort()
            if req.method == "PUT" and "/api/v1/admin/members/" in req.url:
                keys.append(req.headers["idempotency-key"])
                response = route.fetch()
                assert response.ok
                if len(keys) == 1:
                    return route.abort("connectionreset")
                fixture["replay"] = response.json()["data"].get("replayed")
                return route.fulfill(response=response)
            return route.continue_()

        ctx.route("**/*", transport)
        page = ctx.new_page()
        page.set_default_timeout(10000)
        page.add_init_script("sessionStorage.setItem('yanshi:brand-opening:v2','seen')")

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        try:
            page.goto("/admin")
            button("成员").click()
            member = page.locator(".member-row").filter(has_text="林同学")
            member.locator('[title="会员调整"]').click()
            button("续期").click()
            page.get_by_placeholder("如：研友续期一个月").fill("仅用于隔离回归")
            button("确认调整").click()
            expect(page.get_by_text("未确认处理结果", exact=False)).to_be_visible()
            assert "仅用于隔离回归" not in page.evaluate(
                "JSON.stringify(sessionStorage)"
            )
            page.reload()
            button("成员").click()
            member.locator('[title="会员调整"]').click()
            expect(page.get_by_text("上次操作尚未确认", exact=False)).to_be_visible()
            button("续期").click()
            page.get_by_placeholder("如：研友续期一个月").fill("仅用于隔离回归")
            button("确认调整").click()
            expect(page.locator(".sheet-title")).to_have_count(0)
            assert len(keys) == 2 and keys[0] == keys[1]
            assert fixture["replay"] is True
            assert not page.evaluate(
                "Object.keys(sessionStorage).some(k => k.startsWith('yanshi:vip-adjust:'))"
            )
            page.reload()
            button("成员").click()
            expect(member.locator(".tag-vip")).to_be_visible()
            with fixture["factory"]() as db:
                uid = db.query(User).filter_by(nickname="林同学").one().id
                assert (
                    db.query(VipAdjustmentReceipt).filter_by(user_id=uid).count() == 1
                )
                assert (
                    db.query(Audit)
                    .filter_by(user_id=uid, action="admin.update_member")
                    .count()
                    == 1
                )
                assert db.query(EmailJob).filter_by(user_id=uid).count() == 1
                assert db.query(Message).filter_by(user_id=uid, kind="vip").count() == 1
            print("续期响应丢失、同键重试、刷新和单次回执/审计/消息/邮件排队通过")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
