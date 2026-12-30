"""Exercise published legacy media, the operator repair flow and the mobile result."""

import os
from pathlib import Path
from urllib.parse import unquote

from starlette.responses import FileResponse

from app.models import MarketingCampaign
from app.tests.conftest import login
from app.tests.image_samples import jpeg
from app.tests.legacy_discount_browser_check import _open
from app.tests.postgres_room_browser_check import local_site
from app.tests.test_attachment import upload
from app.tests.test_attachment_retention import ROOT, h, member, view
from app.tests.test_help_versions import upload_ops
from app.tests.test_marketing import create_campaign, publish


def test_campaign_artwork_repair(client):
    from playwright.sync_api import expect, sync_playwright

    token = login(client, "admin@test.com", "Admin2028")["access_token"]
    admin = h(token)
    reader = h(member(client, admin, "art@test.com")["access_token"])
    assert client.put(
        "/api/v1/users/me", headers=reader, json={"onboarding_state": "done"}
    ).is_success
    private = upload(client, ROOT + "/image", admin, biz="mistake").json()["data"]["key"]
    banner = upload_ops(client, token)
    campaign = create_campaign(client, admin, banner_key=banner, send_inbox=False)
    cid = campaign["id"]
    publish(client, admin, cid)
    with client.app.state.session_factory() as db:
        db.get(MarketingCampaign, cid).cover_key = private
        db.commit()

    @client.app.get("/activities")
    @client.app.get("/admin/marketing")
    def entry():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("ROOM_CHROMIUM"))
        try:
            mobile = _open(browser, origin, "art@test.com", "Friend2028", 390)
            requests = []
            mobile.on("request", lambda req: requests.append(unquote(req.url)))
            for path in ("/activities", f"/activities?campaign={cid}"):
                mobile.goto(origin + path, wait_until="domcontentloaded")
                expect(mobile.locator("img.campaign-banner")).to_be_visible(timeout=15000)
                expect(mobile.locator(".campaign-icon")).to_have_text("✦")
                expect(mobile.locator(".campaign-actions button").first).to_be_enabled()
                assert not any(private in url for url in requests)

            operator = _open(browser, origin, "admin@test.com", "Admin2028", 1280)
            operator.goto(origin + "/admin/marketing", wait_until="domcontentloaded")
            card = operator.locator(".campaign")
            expect(card).to_contain_text("封面不可用", timeout=15000)
            card.get_by_role("button", name="编辑", exact=True).click()
            operator.get_by_label("上传封面").set_input_files(
                {"name": "cover.jpg", "mimeType": "image/jpeg", "buffer": jpeg(64, 64)}
            )
            expect(operator.locator(".artwork img")).to_have_count(2)
            operator.get_by_role("button", name="清空横幅").click()
            operator.get_by_role("button", name="保存活动").click()
            operator.get_by_role("button", name="确认修改").click()
            expect(card).to_be_visible()
            expect(card).not_to_contain_text("封面不可用")
            mobile.reload(wait_until="domcontentloaded")
            expect(mobile.locator("img.campaign-icon")).to_be_visible(timeout=15000)
            expect(mobile.locator(".campaign-banner")).to_have_count(0)
            # The attachment row may outlive the stored bytes. Simulate a
            # missing object without mutating either original in storage.
            mobile.route("**/attachments/view?*", lambda route: route.fulfill(status=404))
            with mobile.expect_response("**/attachments/view?*") as missing:
                mobile.reload(wait_until="domcontentloaded")
            assert missing.value.status == 404
            expect(mobile.locator(".campaign-icon")).to_have_text("✦")
            expect(mobile.locator(".campaign-actions button").first).to_be_enabled()
            assert view(client, reader, private).status_code == 404
            assert view(client, admin, private).is_success
            assert view(client, reader, banner).is_success
            assert not any(private in url for url in requests)
        finally:
            browser.close()
