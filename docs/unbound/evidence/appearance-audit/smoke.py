"""Exercise T188 in Chromium and read the committed audit trail in a fresh session."""

import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-appearance-audit"))
OUTPUT.mkdir(parents=True, exist_ok=True)
ROUTE = "/api/v1/admin/appearance"
CREDENTIALS = {"email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"]}


def data(response):
    assert response.ok, (response.url.split("?")[0], response.status)
    return response.json()["data"]


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    admin = data(context.request.post(ORIGIN + "/api/v1/auth/login", data=CREDENTIALS))["user"]["id"]
    initial = data(context.request.get(ORIGIN + "/api/v1/site/appearance"))["version"]
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(ORIGIN + "/admin/appearance")
    expect(page.get_by_role("heading", name="把站点改成你的样子")).to_be_visible()

    def action(button, suffix=""):
        with page.expect_response(lambda response: response.url.endswith(ROUTE + suffix)
                                  and response.request.method == "POST") as response:
            button.click()
        return data(response.value)

    def current_version(version):
        expect(page.locator(".version-row.current .v-no")).to_have_text(f"v{version}")

    page.get_by_label("版本名称").fill("装修验收一")
    page.get_by_label("品牌名称").fill("Unbound 验收一")
    first = action(page.get_by_role("button", name="保存草稿", exact=True))
    expect(page.get_by_role("heading", name=f"编辑草稿 #{first['id']}")).to_be_visible()
    page.get_by_label("版本名称").fill("装修验收一已修改")
    publish = page.get_by_role("button", name="保存并发布", exact=True)
    with page.expect_response(lambda response: response.url.endswith(f"{ROUTE}/{first['id']}")
                              and response.request.method == "PATCH") as patch:
        first = action(publish, f"/{first['id']}/publish")
    assert data(patch.value)["name"] == "装修验收一已修改"
    current_version(initial + 1)

    page.get_by_role("button", name="新建草稿", exact=True).click()
    page.get_by_label("版本名称").fill("装修验收二")
    page.get_by_label("品牌名称").fill("Unbound 验收二")
    second = action(page.get_by_role("button", name="保存草稿", exact=True))
    expect(page.get_by_role("heading", name=f"编辑草稿 #{second['id']}")).to_be_visible()
    second = action(publish, f"/{second['id']}/publish")
    current_version(initial + 2)
    row = page.locator(".version-row").filter(has_text="装修验收一已修改")
    rollback = action(row.get_by_role("button", name="回滚到此版本"), f"/{first['id']}/rollback")
    current_version(initial + 3)
    assert rollback["config"]["brand_name"] == first["config"]["brand_name"]
    public = data(context.request.get(ORIGIN + "/api/v1/site/appearance"))
    assert public["version"] == rollback["version"] and public["config"] == first["config"]
    expect(page.locator(".version-row .chip.archived")).to_have_count(initial + 2)

    fresh = p.request.new_context(base_url=ORIGIN + "/api/v1/")
    session = data(fresh.post("auth/login", data=CREDENTIALS))
    rows = data(fresh.get("admin/audit-logs", params={"action": "admin.appearance.", "actor_id": admin},
                          headers={"Authorization": "Bearer " + session["access_token"]}))
    ids = {str(theme["id"]) for theme in (first, second, rollback)}
    rows = [row for row in reversed(rows) if row["detail"].split(",", 1)[0].split("=")[-1] in ids]
    assert [row["action"].rsplit(".", 1)[-1] for row in rows] == [
        "create", "update", "publish", "create", "update", "publish", "rollback",
    ]
    assert all(row["actor_id"] == admin for row in rows)
    assert rows[-1]["detail"] == f"theme_id={rollback['id']},version={initial + 3},source_id={first['id']}"
    assert not errors, errors
    page.screenshot(path=OUTPUT / "appearance-history.png", full_page=True)
    report = {"browser": browser.version, "versions": [first["version"], second["version"], rollback["version"]],
              "auditActions": [row["action"] for row in rows], "actorMatches": True,
              "rollbackSourceAndTargetMatch": True, "freshSession": True, "pageErrors": errors}
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
