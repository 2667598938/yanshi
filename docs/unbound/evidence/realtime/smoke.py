"""Verify #202 and #203 against a running app with an isolated database."""

import json
import os
import secrets
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-realtime-evidence"))
OUTPUT.mkdir(parents=True, exist_ok=True)


def data(response):
    assert response.ok, (response.url.split("?")[0], response.status)
    return response.json()["data"]


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    admin = p.request.new_context(base_url=ORIGIN + "/api/v1/")
    session = data(admin.post("auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    headers = {"Authorization": "Bearer " + session["access_token"]}
    member = {
        "email": f"realtime-{secrets.token_hex(4)}@example.test",
        "password": secrets.token_urlsafe(18),
        "nickname": "实时验收",
    }
    member_id = data(admin.post("admin/members", headers=headers, data=member))["id"]

    def draft(title):
        return data(admin.post("admin/notices", headers=headers, data={
            "title": title, "content": "本地隔离验收", "placements": ["home"],
            "audience": "user", "audience_value": [member_id],
        }))["id"]

    def transition(notice_id, action="publish"):
        return data(admin.post(f"admin/notices/{notice_id}/{action}", headers=headers))

    first = "连接前保存的草稿"
    first_id = draft(first)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    member_session = data(context.request.post(ORIGIN + "/api/v1/auth/login", data={
        "email": member["email"], "password": member["password"],
    }))
    member_headers = {"Authorization": "Bearer " + member_session["access_token"]}
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("""(() => {
      const Native = window.EventSource;
      window.sse = {message: 0, ready: 0, notice: 0};
      window.EventSource = class extends Native {
        constructor(url) {
          super(url);
          window.activeStream = this;
          for (const event of Object.keys(window.sse)) {
            this.addEventListener(event, () => { window.sse[event] += 1; });
          }
        }
      };
    })()""")
    page.goto(ORIGIN + "/")
    shell = page.locator(".app-shell")
    expect(shell).to_have_attribute("data-live", "sse")
    page.wait_for_function("window.sse.ready === 1")

    def disconnect():
        # Trigger the app's transport error path, then leave subsequent network requests real.
        count = page.evaluate("window.sse.ready")
        page.evaluate("window.activeStream.dispatchEvent(new Event('error'))")
        expect(shell).to_have_attribute("data-live", "poll")
        return count

    def notice(title):
        return page.locator(".notice-bar").filter(has_text=title)

    def message(title):
        return page.locator(".msg-row").filter(has_text=title)

    transition(first_id)
    expect(notice(first)).to_be_visible(timeout=10000)
    assert page.evaluate("window.sse.notice") >= 1
    notice(first).get_by_role("button", name="隐藏这条公告").click()
    expect(notice(first)).to_have_count(0)
    second = "连接后新建的公告"
    transition(draft(second))
    expect(notice(second)).to_be_visible(timeout=10000)
    expect(notice(first)).to_have_count(0)

    notice(second).locator(".notice-body").click()
    page.wait_for_url("**/messages")
    expect(message(first)).to_be_visible()
    message(first).click()
    expect(page.locator(".detail-title")).to_have_text(first)
    count = page.evaluate("window.sse.message")
    third = "阅读详情期间送达"
    transition(draft(third))
    page.wait_for_function("count => window.sse.message > count", arg=count)
    assert any(row["title"] == third for row in data(context.request.get(
        ORIGIN + "/api/v1/messages", headers=member_headers,
    )))
    expect(page.locator(".detail-title")).to_have_text(first)
    expect(message(third)).to_have_count(0)
    page.get_by_role("button", name="关闭", exact=True).click()
    expect(message(third)).to_be_visible()

    fourth = "消息列表断线期间送达"
    ready_before = disconnect()
    transition(draft(fourth))
    page.wait_for_function("count => window.sse.ready > count", arg=ready_before)
    expect(message(fourth)).to_be_visible(timeout=15000)

    page.go_back(wait_until="domcontentloaded")
    expect(notice(fourth)).to_be_visible()
    expect(notice(first)).to_have_count(0)
    page.set_viewport_size({"width": 390, "height": 844})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    fifth = "首页断线期间发布"
    ready_before = disconnect()
    fifth_id = draft(fifth)
    transition(fifth_id)
    page.wait_for_function("count => window.sse.ready > count", arg=ready_before)
    expect(notice(fifth)).to_be_visible(timeout=15000)
    assert page.evaluate("document.documentElement.scrollWidth") == 390
    page.screenshot(path=OUTPUT / "home-reconnected-390-dark.png", full_page=True)
    transition(fifth_id, "revoke")
    expect(notice(fifth)).to_have_count(0, timeout=10000)
    # Use the final DOM state and actual SSE count; keep tickets and fixture data out of the report.
    assert not errors, errors
    report = {
        "browser": browser.version,
        "oldDraftAndNewPublication": True,
        "dismissalSurvivesRouteRemount": True,
        "openDetailPreservedAndCloseCatchesUp": True,
        "inboxCatchesUpOnReconnect": True,
        "homeCatchesUpOnReconnect": True,
        "revokedNoticeRemoved": True,
        "transportInterruption": "browser EventSource error dispatched, app closes and reconnects",
        "streamEvents": page.evaluate("window.sse"),
        "viewports": [[1440, 900], [390, 844]],
        "pageErrors": errors,
    }
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
