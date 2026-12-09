"""Verify #200 with an empty isolated database and the real home route."""

import json
import os
import secrets
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-notice-placement"))
OUTPUT.mkdir(parents=True, exist_ok=True)


def data(response):
    assert response.ok, (response.url.split("?")[0], response.status)
    return response.json()["data"]


with sync_playwright() as p:
    admin = p.request.new_context(base_url=ORIGIN + "/api/v1/")
    login = data(admin.post("auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    headers = {"Authorization": "Bearer " + login["access_token"]}
    member = {"email": f"placement-{secrets.token_hex(5)}@example.test",
              "password": secrets.token_urlsafe(18), "nickname": "展位验收"}
    member_id = data(admin.post("admin/members", headers=headers, data=member))["id"]

    def publish(title, placement, priority):
        created = data(admin.post("admin/notices", headers=headers, data={
            "title": title, "content": "隔离展位验收", "placements": [placement],
            "priority": priority, "audience": "user", "audience_value": [member_id],
        }))
        data(admin.post(f"admin/notices/{created['id']}/publish", headers=headers))
        return created["id"]

    home = "低优先级首页公告"
    home_id = publish(home, "home", 1)
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    member_login = data(context.request.post(ORIGIN + "/api/v1/auth/login", data={
        "email": member["email"], "password": member["password"],
    }))
    member_headers = {"Authorization": "Bearer " + member_login["access_token"]}
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    report = {"browser": browser.version, "cases": []}
    for count in range(1, 33):
        publish(f"高优先级弹窗 {count}", "popup", 99)
        if count not in {29, 30, 32}:
            continue
        with page.expect_response("**/api/v1/notices/active?placement=home") as response:
            page.goto(ORIGIN + "/", wait_until="domcontentloaded")
        assert [row["id"] for row in data(response.value)] == [home_id]
        expect(page.locator(".notice-bar").filter(has_text=home)).to_be_visible()
        expect(page.locator(".notice-bar").filter(has_text="高优先级弹窗")).to_have_count(0)
        popups = data(context.request.get(ORIGIN + "/api/v1/notices/active?placement=popup",
                                          headers=member_headers))
        assert len(popups) == min(30, count)
        assert popups[0]["title"] == f"高优先级弹窗 {count}"
        report["cases"].append({"unrelatedPopups": count, "homeMatches": 1, "popupMatches": len(popups)})
    assert not errors, errors
    report["pageErrors"] = errors
    page.screenshot(path=OUTPUT / "home-after-32-popups.png")
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
