"""Check SFU-off behavior using a disposable local API. No LiveKit service needed.

Build web/dist. From server with the browser test requirements installed run
ROOM_SFU_ENABLED=false python -m pytest -q ../web/tests/sfu_disabled_browser_check.py
Set ROOM_CHROMIUM to use an existing local Chromium executable.
"""

import os
import secrets

import pytest
from app.models import Room, User
from app.tests.conftest import login
from app.tests.postgres_room_browser_check import local_site
from app.tests.test_help import admin_headers
from playwright.sync_api import expect, sync_playwright

pytest_plugins = ["app.tests.conftest"]


@pytest.mark.parametrize("width", [390, 1366])
def test_disabled_legacy_room(client, width):
    cfg = client.app.state.settings
    assert cfg.environment == "test" and cfg.database_url.startswith("sqlite:///")
    assert cfg.room_sfu_enabled is False
    cfg.features += ",av_room"
    cred = {
        "email": "room-owner@example.invalid",
        "password": secrets.token_urlsafe(16) + "A4x!",
    }
    account = client.post(
        "/api/v1/admin/members",
        headers=admin_headers(client),
        json={**cred, "nickname": "测试房主"},
    )
    assert account.is_success
    with client.app.state.session_factory() as db:
        db.get(User, account.json()["data"]["id"]).vip_permanent = True
        db.commit()
    auth = {"Authorization": "Bearer " + login(client, **cred)["access_token"]}
    room = client.post(
        "/api/v1/rooms",
        headers=auth,
        json={"name": "历史房间", "visibility": "private", "accept_sharing": True},
    ).json()["data"]
    rid = room["id"]
    url = f"/api/v1/rooms/{rid}"
    denied = client.patch(
        url,
        headers=auth,
        json={"room_type": "av_room", "media_mode": "sfu", "capacity": 25},
    )
    assert denied.status_code == 403 and denied.json()["code"] == 40310
    # Simulate a persisted legacy room without ever starting or enabling SFU.
    with client.app.state.session_factory() as db:
        old = db.get(Room, rid)
        old.room_type, old.media_mode, old.capacity = "av_room", "sfu", 25
        db.commit()
    denied = client.get(url + "/sfu-token", headers=auth)
    assert denied.status_code == 403 and denied.json()["code"] == 40310
    assert client.put(
        "/api/v1/users/me", headers=auth, json={"onboarding_state": "done"}
    ).is_success
    assert client.get(url, headers=auth).status_code == 403
    second = client.post(
        "/api/v1/rooms",
        headers=auth,
        json={"name": "普通房间", "visibility": "private", "accept_sharing": True},
    )
    assert second.is_success
    normal = second.json()["data"]["id"]
    assert client.get(f"/api/v1/rooms/{normal}", headers=auth).status_code == 200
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
            assert ctx.request.post(origin + "/api/v1/auth/login", data=cred).ok
            page = ctx.new_page()
            requested = []
            page.on(
                "request",
                lambda req: requested.append(req.url.split("?")[0].split("/")[-1]),
            )
            page.goto(f"{origin}/rooms/{rid}", wait_until="domcontentloaded")
            old = page.locator(".room-card").filter(has_text="历史房间")
            expect(old).to_be_visible(timeout=20000)
            expect(old).to_be_disabled()
            expect(old).to_contain_text("SFU 未部署")
            expect(old.locator(".rc-code")).to_have_count(0)
            expect(page.locator(".room-media")).to_have_count(0)
            fresh = page.locator(".room-card").filter(has_text="普通房间")
            expect(fresh).to_be_enabled()
            fresh.click()
            expect(page.locator(".visit-toggle")).to_be_visible()
            page.get_by_label("房间设置").click()
            page.locator(".sheet label").filter(has_text="房间类型").locator(
                "select"
            ).select_option("av_room")
            mode = page.get_by_label("音视频模式", exact=True)
            expect(mode).to_have_value("mesh")
            expect(mode.locator('[value="sfu"]')).to_be_disabled()
            page.locator(".sheet").get_by_role(
                "button", name="保存", exact=True
            ).click()
            expect(page.locator(".room-media")).to_be_visible()
            with client.app.state.session_factory() as db:
                row = db.get(Room, normal)
                assert db.get(Room, rid).media_mode == "sfu"
                assert (row.media_mode, row.capacity) == ("mesh", 6)
            assert not any(
                x == "sfu-token" or x.startswith("RoomSfuMedia-") for x in requested
            )
        finally:
            browser.close()
