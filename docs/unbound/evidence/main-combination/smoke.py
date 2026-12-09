"""Verify merged notice filtration, read receipt and navigation focus on a separate preview."""
import json
import os
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.getenv("UNBOUND_WEB", "http://127.0.0.1:3002")
API = f"{ORIGIN}/api/v1"


def data(response):
    assert response.ok, (response.url, response.status)
    return response.json()["data"]


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    api = playwright.request.new_context()
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    admin = data(api.post(f"{API}/auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    creds = {"email": f"combined-{uuid4().hex[:10]}@example.test", "password": uuid4().hex}
    data(api.post(f"{API}/admin/members", headers=admin_headers,
                  data={**creds, "nickname": "组合验收"}))
    user = data(context.request.post(f"{API}/auth/login", data=creds))
    user_headers = {"Authorization": f"Bearer {user['access_token']}"}

    def publish(title, location, force=False):
        row = data(api.post(f"{API}/admin/notices", headers=admin_headers, data={
            "title": title, "content": "隔离数据库中的真实公告验收", "kind": "maintenance",
            "priority": 8, "audience": "all", "placements": [location],
            "link": "/messages", "force": force,
        }))
        data(api.post(f"{API}/admin/notices/{row['id']}/publish", headers=admin_headers))
        return row["id"]

    focus = publish("组合检查公告", "popup", True)
    for index in range(31):
        publish(f"组合检查非弹窗公告 {index + 1:02d}", "home")
    feed = data(api.get(f"{API}/notices/active?placement=popup", headers=user_headers))
    notice = next(row for row in feed if row["id"] == focus)
    assert notice["message_id"] and notice["is_read"] is False

    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(ORIGIN)
    popup = page.get_by_role("dialog", name="组合检查公告")
    search = page.get_by_role("dialog", name="页面搜索")
    expect(popup).to_be_visible()
    page.keyboard.press("Control+k")
    expect(search).to_have_count(0)
    popup.get_by_role("button", name="查看详情").click()
    page.wait_for_url(ORIGIN + "/messages")
    after = data(api.get(f"{API}/notices/active?placement=popup", headers=user_headers))
    assert next(row for row in after if row["id"] == focus)["is_read"] is True
    page.keyboard.press("Control+k")
    expect(search).to_be_visible()
    expect(search.get_by_role("combobox")).to_be_focused()
    assert not errors, errors

    Path(os.environ["UNBOUND_COMBINATION_REPORT"]).write_text(json.dumps({
        "browser": browser.version, "nonPopupNotices": 31, "matchingPopupVisible": True,
        "readReceiptPersisted": True, "forcedPopupRetainedKeyboardPriority": True, "pageErrors": errors,
    }, ensure_ascii=False, indent=2) + "\n")
