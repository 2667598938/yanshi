"""在隔离应用核验新标识确认前无账户、无登录。仅注入本机合成供应商结果。"""

import os
from unittest.mock import patch

from check_release_ui import server
from playwright.sync_api import expect, sync_playwright


def main():
    from app.infra.services.transient import digest
    from app.models import User
    from app.modules.account.routes import oauth

    state = {}
    phone = "13800138000"

    def prepare(client):
        app = client.app
        settings = app.state.settings
        assert settings.environment == "test" and not settings.smtp_host
        settings.auth_channels = "email,phone,qq"
        settings.qq_app_id = settings.qq_app_secret = "fixture"
        settings.registration_open = True
        state.update(app=app, settings=settings)

    async def profile(*args):
        return "synthetic", "新同学", ""

    def count():
        with state["app"].state.session_factory() as db:
            return db.query(User).count()

    expect.set_options(timeout=15000)
    with (
        patch.object(oauth, "_qq_profile", profile),
        server(prepare) as origin,
        sync_playwright() as pw,
    ):
        state["settings"].public_origin = origin
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        for provider, width in (("phone", 390), ("qq", 1280)):
            for confirm in (False, True):
                before = count()
                ctx = browser.new_context(
                    base_url=origin,
                    viewport={"width": width, "height": 844},
                    service_workers="block",
                )
                ctx.route(
                    "**/*",
                    lambda r: (
                        r.continue_()
                        if r.request.url.startswith(origin + "/")
                        else r.abort()
                    ),
                )
                page = ctx.new_page()
                page.add_init_script(
                    "sessionStorage.setItem('yanshi:brand-opening:v2','seen')"
                )
                submit = page.locator(".primary-btn")
                agree = page.locator("#auth-agree")
                if provider == "phone":
                    state["app"].state.transient.set(
                        "phone-code:" + digest(phone), digest("123456"), 300
                    )
                    page.goto("/login")
                    page.get_by_role("button", name="手机号", exact=True).click()
                    page.locator("#auth-phone").fill(phone)
                    page.locator("#auth-phone-code").fill("123456")
                    agree.check()
                    submit.click()
                else:
                    url = "/api/v1/auth/oauth/qq/"
                    token = ctx.request.get(
                        url + "authorize?accepted_terms=true"
                    ).json()["data"]["state"]
                    page.goto(url + "callback?format=html&code=fixture&state=" + token)
                expect(submit).to_contain_text("本人确认注册")
                expect(agree).not_to_be_checked()
                assert "oauth_ticket" not in page.url and count() == before
                if confirm:
                    agree.check()
                    submit.click()
                    expect(
                        page.get_by_text("注册成功，请使用刚才的方式重新登录。")
                    ).to_be_visible()
                assert not any("refresh" in cookie["name"] for cookie in ctx.cookies())
                ctx.close()
                assert count() == before + int(confirm)
                print(
                    provider, width, "已确认，未自动登录" if confirm else "关闭无落库"
                )
        browser.close()


if __name__ == "__main__":
    main()
