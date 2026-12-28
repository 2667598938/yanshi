"""构建后在隔离应用上验证本人确认、Owner 二次校验及异端找回。禁止真实邮件。"""

import base64
import os
import re
import secrets
import time
from pathlib import Path

from check_release_ui import ADMIN, _workspace, server
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from playwright.sync_api import expect, sync_playwright


def main():
    from app.models import User
    from app.modules.account.services.security import hash_password
    from app.tests.conftest import read_latest_code, workspace_proof

    expect.set_options(timeout=15000)
    seed = secrets.token_bytes(20)
    state = {}
    email = "new-consent@example.invalid"

    def prepare(client):
        settings = client.app.state.settings
        assert settings.environment == "test" and not settings.smtp_host
        settings.mail_console = False
        settings.owner_subject = "operator"
        settings.owner_password_hash = hash_password("Operator2028")
        settings.owner_totp_secret = base64.b32encode(seed).decode()
        state.update(
            factory=client.app.state.session_factory, mail=settings.mail_directory
        )

    with server(prepare) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )

        def page(width):
            ctx = browser.new_context(
                base_url=origin,
                viewport={"width": width, "height": 844},
                service_workers="block",
                reduced_motion="reduce",
            )
            ctx.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(origin + "/")
                    else route.abort()
                ),
            )
            p = ctx.new_page()
            p.set_default_timeout(15000)
            p.add_init_script(
                "sessionStorage.setItem('yanshi:brand-opening:v2','seen')"
            )
            return p

        def capture(p, filename):
            if os.environ.get("YS_EVIDENCE"):
                p.screenshot(
                    path=Path(os.environ["YS_EVIDENCE"]) / filename, full_page=True
                )

        member = page(390)
        member.goto("/login")
        member.locator("#auth-email").fill(email)
        with member.expect_response("**/auth/email-code"):
            member.get_by_text("获取验证码", exact=True).click()
        member.locator("#auth-email-code").fill(read_latest_code(state["mail"]))
        member.locator("#auth-agree").check()
        member.locator(".primary-btn").click()
        expect(member.get_by_text("本人确认注册", exact=True)).to_be_visible()
        expect(member.locator("#auth-agree")).not_to_be_checked()
        with state["factory"]() as db:
            assert not db.query(User).filter_by(email=email).count()
        capture(member, "confirm.png")
        member.locator("#auth-nickname").fill("验证同学")
        member.locator("#auth-password").fill("Before2028")
        member.locator("#auth-confirm").fill("Before2028")
        member.locator("#auth-agree").check()
        member.locator(".primary-btn").click()
        expect(
            member.get_by_text("注册成功，请用密码登录", exact=False)
        ).to_be_visible()
        assert not member.context.cookies()
        print("AUTH-D04 390px 验证无建号，确认建号，不自动登录", flush=True)

        owner = page(1280)
        assert owner.request.post(
            "/api/v1/auth/login", data={"email": ADMIN[0], "password": ADMIN[1]}
        ).ok
        owner.goto("/admin")
        expect(owner.get_by_role("heading", name="验证后台身份")).to_be_visible()
        assert not owner.locator(".member-row").count()
        owner.get_by_label("后台账号", exact=True).fill("isolated-operator")
        owner.get_by_label("后台密码", exact=True).fill("SyntheticOperator2028")
        if time.time() % 30 > 26:
            time.sleep(4)
        owner.get_by_label("后台动态口令", exact=True).fill(
            workspace_proof(_workspace[origin])["otp"]
        )
        owner.get_by_role("button", name="验证并进入后台").click()
        expect(owner.get_by_text("锁定后台", exact=True)).to_be_visible()
        print("AUTH-D08 后台口令和动态口令验证通过", flush=True)
        owner.get_by_role("button", name="成员", exact=True).click()
        row = owner.locator(".member-row").filter(has_text="验证同学")
        row.locator('[title="协助恢复"]').click()
        owner.get_by_label("独立恢复账号").fill("operator")
        owner.get_by_label("操作员密码").fill("Operator2028")
        if time.time() % 30 > 26:
            time.sleep(4)
        owner.get_by_label("动态口令").fill(
            TOTP(seed, 6, SHA1(), 30).generate(int(time.time())).decode()
        )
        owner.get_by_text("核对恢复方式", exact=True).click()
        expect(owner.get_by_text("已核实本人邮箱。", exact=False)).to_be_visible()
        assert not any("恢复凭证" in path.read_text() for path in state["mail"].glob("*.txt"))
        owner.get_by_text("确认发送恢复凭证", exact=True).click()
        expect(owner.get_by_text("已发送，等待本人完成", exact=True)).to_be_visible()
        capture(owner, "waiting.png")
        mail = next(
            f.read_text()
            for f in state["mail"].glob("*.txt")
            if "恢复凭证" in f.read_text()
        )
        code = re.search("[A-Za-z0-9_-]{43}", mail)[0]
        assert code not in owner.content()
        print("AUTH-D08 1280px 独立账号与动态口令，发件仅使用本地目录", flush=True)

        device = page(390)
        device.goto("/login?mode=forgot")
        device.locator("#auth-email").fill(email)
        device.locator("#auth-email-code").fill(code)
        device.locator("#auth-password").fill("After2028")
        device.locator("#auth-confirm").fill("After2028")
        device.locator(".primary-btn").click()
        expect(
            device.get_by_text("密码已重置，请用新密码登录", exact=False)
        ).to_be_visible()
        owner.get_by_text("刷新工单", exact=True).click()
        expect(owner.get_by_text("本人已完成恢复", exact=True)).to_be_visible()
        capture(owner, "completed.png")
        assert device.request.post(
            "/api/v1/auth/login", data={"email": email, "password": "After2028"}
        ).ok
        owner.get_by_role("button", name="关闭", exact=True).last.click()
        owner.get_by_text("锁定后台", exact=True).click()
        expect(owner.get_by_role("heading", name="验证后台身份")).to_be_visible()
        assert not owner.locator(".member-row").count()
        print("AUTH-D09 异端本人恢复，状态回读成功，新密码登录成功")
        browser.close()


if __name__ == "__main__":
    main()
