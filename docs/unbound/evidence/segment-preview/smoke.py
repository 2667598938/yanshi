"""Verify #201 against the real segment and support endpoints on an isolated API."""

import json
import os
import secrets
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-segment-preview"))
OUTPUT.mkdir(parents=True, exist_ok=True)


def data(response):
    assert response.ok, (response.url.split("?")[0], response.status)
    return response.json()["data"]


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    base = ORIGIN + "/api/v1"
    admin = data(context.request.post(base + "/auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    headers = {"Authorization": "Bearer " + admin["access_token"]}
    preview_api = base + "/admin/segments/preview"
    before_all = data(context.request.post(preview_api, headers=headers, data={"rules": {}}))["member_count"]
    before_support = data(context.request.post(preview_api, headers=headers,
                                               data={"rules": {"has_support": True}}))["member_count"]
    run_id = secrets.token_hex(4)
    members = []
    for index in range(2):
        credentials = {"email": f"segment-{run_id}-{index}@example.test",
                       "password": secrets.token_urlsafe(18)}
        nickname = f"分群成员 {run_id} {index}"
        data(context.request.post(base + "/admin/members", headers=headers,
                                  data={**credentials, "nickname": nickname}))
        members.append(nickname)
        if index == 0:
            visitor = p.request.new_context()
            login = data(visitor.post(base + "/auth/login", data=credentials))
            data(visitor.post(base + "/support/tickets",
                              headers={"Authorization": "Bearer " + login["access_token"]},
                              data={"subject": "分群筛选验收", "description": "隔离测试的客服工单。"}))
            visitor.dispose()

    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(ORIGIN + "/admin/segments")
    page.get_by_role("button", name="新建分群").click()
    name = f"分群验收 {run_id}"
    page.get_by_label("分群标识").fill(f"preview_{run_id}")
    page.get_by_label("名称", exact=True).fill(name)
    condition = page.get_by_label("提交过客服工单")
    condition.check()
    button = page.get_by_role("button", name="预览人数")
    status = page.locator(".preview [role=status]")
    with page.expect_response("**/api/v1/admin/segments/preview") as first:
        button.click()
    assert data(first.value)["member_count"] == before_support + 1
    expect(status).to_contain_text(f"当前命中 {before_support + 1} 人")
    condition.uncheck()
    expect(status).to_have_text("条件已修改，请重新预览。")
    assert "当前命中" not in status.inner_text()
    with page.expect_response("**/api/v1/admin/segments/preview") as second:
        button.click()
    assert data(second.value)["member_count"] == before_all + 2
    expect(status).to_contain_text(f"当前命中 {before_all + 2} 人")
    with page.expect_response(lambda response: response.url.endswith("/api/v1/admin/segments")
                              and response.request.method == "POST") as save:
        page.get_by_role("button", name="保存分群").click()
    segment = data(save.value)
    assert segment["rules"] == {}
    with page.expect_response(
        lambda response: response.url.split("?", 1)[0].endswith(
            f"/api/v1/admin/segments/{segment['id']}/members"
        )
    ) as saved:
        page.locator("article").filter(has_text=name).get_by_role("button", name="查看成员").click()
    assert data(saved.value)["total"] == before_all + 2
    for nickname in members:
        expect(page.locator(".member-list").get_by_text(nickname, exact=True)).to_be_visible()
    assert not errors, errors
    page.screenshot(path=OUTPUT / "segment-members.png", full_page=True)
    report = {"browser": browser.version, "matchedWithTicket": before_support + 1,
              "matchedWithoutCondition": before_all + 2, "stalePreviewCleared": True,
              "savedMembersMatchNewRules": True, "pageErrors": errors}
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
