"""Self-contained cockpit check on a disposable API using the built web client."""

import json
import os
from datetime import timedelta
from pathlib import Path

import pytest
from app.models.operations import CommerceManualOrder
from app.tests.postgres_room_browser_check import local_site
from app.tests.test_help import admin_headers
from app.tests.test_operations import _proof_attachment, h, member, setup_contact
from app.time import utcnow
from playwright.sync_api import expect, sync_playwright
from starlette.responses import FileResponse

pytest_plugins = ["app.tests.conftest"]


@pytest.mark.parametrize("width", [390, 1280])
def test_confirmed(client, width, monkeypatch):
    cfg = client.app.state.settings
    assert cfg.environment == "test" and cfg.database_url.startswith("sqlite:///")
    ah = admin_headers(client)
    user = member(client, ah)
    uh = h(user["access_token"])
    setup_contact(client, ah)
    path = "/api/v1/commerce/manual-orders"

    def create(key):
        return client.post(
            path, headers=uh, json={"sku": "vip_monthly", "idempotency_key": key}
        ).json()["data"]["order_no"]

    num = create("due-first")
    other = create("not-confirmed")
    proof = _proof_attachment(client, user["user"]["id"])
    assert client.post(
        f"{path}/{num}/proof", headers=uh, json={"proof_keys": [proof]}
    ).is_success
    now = utcnow()
    monkeypatch.setattr("app.routers.admin.utcnow", lambda: now)
    monkeypatch.setattr("app.services.operations.utcnow", lambda: now)
    with client.app.state.session_factory.begin() as db:
        for key, minutes in [(num, 120), (other, 17)]:
            record = db.query(CommerceManualOrder).filter_by(order_no=key).one()
            record.created_at = now - timedelta(minutes=minutes)

    @client.app.get("/admin/cockpit")
    def page_entry():
        return FileResponse(Path.cwd().parent / "web/dist/index.html")

    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("ROOM_CHROMIUM"))
        try:
            ctx = browser.new_context(
                locale="zh-CN",
                viewport={"width": width, "height": 850},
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
            login = ctx.request.post(
                origin + "/api/v1/auth/login",
                data={"email": cfg.admin_email, "password": cfg.admin_password},
            )
            assert login.ok
            page = ctx.new_page()
            page.add_init_script(
                "localStorage.setItem('yanshi:session', JSON.stringify("
                + json.dumps(login.json()["data"]["user"])
                + "))"
            )
            url = origin + "/admin/cockpit"
            page.goto(url)
            total = page.locator(".queue strong").first
            expect(total).to_have_text("2")
            due = page.locator(".confirmed-orders")
            expect(due).to_have_count(0)
            expect(page.locator(".queue").first).to_contain_text("最久 2 小时")
            page.locator(".queue").first.click()
            page.locator(".table .row").filter(has_text=num).click()
            state = page.locator(".detail-head em")
            expect(state).to_have_text("待审核")
            page.get_by_role("button", name="确认已收款", exact=True).click()
            expect(state).to_have_text("已确认收款")
            page.goto(url)
            expect(total).to_have_text("2")
            expect(page.locator(".queue").first).to_contain_text("最久 17 分钟")
            expect(due).to_contain_text("其中 1 单已收款待履约")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            due.click()
            expect(page.locator(".toolbar select")).to_have_value("confirmed")
            rows = page.locator(".table .row")
            expect(rows).to_have_count(1)
            expect(rows.first).to_contain_text(num)
            rows.first.click()
            expect(page.locator(".detail-head strong")).to_have_text(num)
            assert page.url.endswith("/" + num + "?status=confirmed")
            page.get_by_role("button", name="开通/发放", exact=True).click()
            expect(state).to_have_text("已履约")
            page.goto(url)
            expect(total).to_have_text("1")
            expect(due).to_have_count(0)
            with client.app.state.session_factory() as db:
                assert (
                    db.query(CommerceManualOrder).filter_by(order_no=num).one().status
                    == "fulfilled"
                )
                assert (
                    db.query(CommerceManualOrder).filter_by(order_no=other).one().status
                    == "awaiting_contact"
                )
        finally:
            browser.close()
