"""Run against the Vite app and its isolated, migrated FastAPI test database.

Enable registration and the development phone channel without SMTP or OAuth credentials.
Use an isolated admin account and a private development mail directory.
"""

import json
import os
import re
import secrets
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-auth-evidence"))
OUTPUT.mkdir(parents=True, exist_ok=True)
MAIL_DIR = Path(os.environ["MAIL_DIRECTORY"])
ADMIN = os.environ["ADMIN_EMAIL"]


def read_code(email):
    messages = sorted(MAIL_DIR.glob("*.txt"), key=lambda path: path.stat().st_mtime_ns)
    for message in reversed(messages):
        text = message.read_text(encoding="utf-8")
        if text.startswith(f"To: {email}\n"):
            return re.search(r"验证码是 (\d{6})", text)[1]
    raise AssertionError("Expected a message in the isolated mailbox")


def request(page, path, click):
    with page.expect_response(lambda response: response.url.endswith(path)) as response:
        click()
    assert response.value.ok, (path, response.value.status)
    return response.value.json()["data"]


def login_page(browser, **options):
    page = browser.new_page(**options)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    return page, errors


report = {"viewports": []}
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    report["browser"] = browser.version
    for width, height in [(1920, 1080), (1440, 900), (1280, 800), (1024, 768),
                          (768, 1024), (390, 844), (360, 800)]:
        for theme in ("light", "dark"):
            page, errors = login_page(browser, viewport={"width": width, "height": height},
                                      color_scheme=theme, reduced_motion="reduce")
            with page.expect_response("**/api/v1/config/public") as config_response:
                page.goto(f"{ORIGIN}/login", wait_until="domcontentloaded")
            config = config_response.value.json()["data"]
            assert config["email_code_available"] and config["password_reset_available"]
            expect(page.get_by_role("button", name="账号密码")).to_be_visible()
            expect(page.get_by_role("button", name="手机号", exact=True)).to_be_visible()
            summary = page.locator(".method-directory summary")
            summary.focus()
            page.keyboard.press("Enter")
            expect(summary).to_be_focused()
            methods = page.get_by_role("list", name="登录方式可用状态")
            expect(methods.get_by_role("listitem")).to_have_count(13)
            expect(methods.locator(".available")).to_have_count(3)
            expect(methods.get_by_role("listitem").filter(has_text="Passkey")).to_contain_text("暂未开放")
            assert methods.evaluate("element => getComputedStyle(element).animationName") == "none"
            assert page.evaluate("document.documentElement.scrollWidth") == width
            assert not errors
            if width in (1440, 390):
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=OUTPUT / f"auth-methods-{width}-{theme}.png", full_page=True)
            page.keyboard.press("Space")
            expect(methods).to_be_hidden()
            report["viewports"].append({"width": width, "height": height, "theme": theme})
            page.close()

    page, errors = login_page(browser, viewport={"width": 1440, "height": 900})
    page.goto(f"{ORIGIN}/login")
    expect(page.locator(".brand-opening")).to_have_count(0)
    samples = page.evaluate("""async () => {
      const directory = document.querySelector('.method-directory');
      const list = directory.querySelector('ul');
      directory.querySelector('summary').click();
      const frames = [];
      for (let index = 0; index < 20; index++) {
        await new Promise(resolve => requestAnimationFrame(resolve));
        frames.push(getComputedStyle(list).clipPath);
      }
      return frames;
    }""")
    assert len(set(samples)) >= 5
    report["disclosureFrames"] = samples
    assert not errors
    page.close()

    page, errors = login_page(browser, reduced_motion="reduce")
    page.route("**/api/v1/config/public", lambda route: route.abort("internetdisconnected"), times=1)
    page.goto(f"{ORIGIN}/login")
    expect(page.get_by_role("button", name="重试", exact=True)).to_be_visible()
    expect(page.locator("#auth-password")).to_be_visible()
    page.locator(".method-directory summary").click()
    expect(page.get_by_role("listitem").filter(has_text="微信")).to_contain_text("待确认")
    request(page, "/api/v1/config/public", page.get_by_role("button", name="重试", exact=True).click)
    expect(page.get_by_role("listitem").filter(has_text="微信")).to_contain_text("暂未开放")
    expect(page.locator("#auth-email-code")).to_be_visible()
    assert not errors
    report["configRetry"] = "network abort, password fallback, live retry"
    page.close()

    page, errors = login_page(browser, reduced_motion="reduce")
    page.goto(f"{ORIGIN}/login")
    page.get_by_role("button", name="注册", exact=True).click()
    email = f"auth-smoke-{secrets.token_hex(5)}@example.test"
    password = secrets.token_urlsafe(18)
    page.locator("#auth-email").fill(email)
    page.locator("#auth-nickname").fill("浏览器验收")
    request(page, "/api/v1/auth/email-code", page.get_by_role("button", name="获取验证码").click)
    page.locator("#auth-email-code").fill(read_code(email))
    page.locator("#auth-password").fill(password)
    page.locator("#auth-confirm").fill(password)
    page.locator("#auth-agree").check()
    request(page, "/api/v1/auth/register", page.get_by_role("button", name="创建账号").click)
    expect(page.get_by_role("heading", name="创建学习账号")).to_have_count(0)
    assert not errors
    report["registration"] = "isolated FastAPI registration using local delivery"
    page.close()

    page, errors = login_page(browser, reduced_motion="reduce")
    page.goto(f"{ORIGIN}/login?mode=forgot")
    expect(page.get_by_role("button", name="注册", exact=True)).to_be_visible()
    page.locator("#auth-email").fill(ADMIN)
    request(page, "/api/v1/auth/email-code", page.get_by_role("button", name="获取验证码").click)
    page.locator("#auth-email-code").fill(read_code(ADMIN))
    password = secrets.token_urlsafe(18)
    page.locator("#auth-password").fill(password)
    page.locator("#auth-confirm").fill(password)
    request(page, "/api/v1/auth/reset-password", page.get_by_role("button", name="重置密码").click)
    page.locator("#auth-password").fill(password)
    request(page, "/api/v1/auth/login", page.locator("form button[type=submit]").click)
    page.wait_for_url("**/admin")
    assert not errors
    report["passwordRecovery"] = "isolated reset verified by real password login"
    browser.close()

(OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"viewports": len(report["viewports"]), "distinctMotionFrames": len(set(samples)),
                  "configRetry": report["configRetry"], "registration": report["registration"],
                  "passwordRecovery": report["passwordRecovery"]}, ensure_ascii=False))
