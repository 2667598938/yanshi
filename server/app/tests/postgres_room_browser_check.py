"""Opt-in browser tests for room presence, sessions and sharing on a migrated DB."""

import os
import socket
import time
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from threading import Thread

import uvicorn
from sqlalchemy import select
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles

from app.models import RoomMember
from app.services.presence import WINDOW
from app.tests.test_room_scopes import grant, state
from app.tests.test_room_sharing import account, admin, join, room
from app.time import utcnow


@contextmanager
def local_site(app):
    dist = Path(__file__).resolve().parents[3] / "web" / "dist"
    assert (dist / "index.html").is_file(), "Build web with npm run build before this check"

    @app.get("/rooms/{room_id}")
    def room_page(room_id: int):
        return FileResponse(dist / "index.html")

    app.mount("/", StaticFiles(directory=dist, html=True))
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", access_log=False))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        worker = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                assert worker.is_alive() and time.monotonic() < deadline, "Test server failed"
                time.sleep(0.05)
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            worker.join(timeout=15)
            assert not worker.is_alive()


@contextmanager
def room_browser(client):
    from playwright.sync_api import sync_playwright

    assert client.app.state.engine.dialect.name == "postgresql"
    owner = admin(client)
    _, a = account(client, owner, 1)
    _, b = account(client, owner, 2)
    for user in (a, b):
        assert client.put(
            "/api/v1/users/me", headers=user, json={"onboarding_state": "done"}
        ).is_success
    target = room(client, a, "断线恢复")
    join(client, b, target)
    errors = []

    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("ROOM_CHROMIUM"))

        def open_room(n, width):
            context = browser.new_context(viewport={"width": width, "height": 900}, locale="zh-CN")
            context.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(origin + "/")
                    else route.abort()
                ),
            )
            response = context.request.post(
                origin + "/api/v1/auth/login",
                data={"email": f"circle-{n}@test.com", "password": "Circle2026!"},
            )
            assert response.ok
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(15000)
            page.goto(f"{origin}/rooms/{target['id']}", wait_until="domcontentloaded")
            page.locator(".visit-toggle").wait_for()
            return page

        try:
            yield open_room, target["id"], a, b
            assert not errors, errors
        finally:
            browser.close()


def test_room_disconnect_recovery_and_takeover(client):
    from playwright.sync_api import expect

    with room_browser(client) as (open_room, _, _, _):

        def change(page, action):
            with page.expect_response(
                lambda res: (
                    res.request.method == "POST"
                    and res.url.endswith("/group/presence")
                    and res.request.post_data_json.get("position_action") == action
                )
            ) as receipt:
                if action == "resume":
                    page.reload(wait_until="domcontentloaded")
                else:
                    page.locator(".visit-toggle").click()
            assert receipt.value.ok
            result = receipt.value.json()["data"]
            assert result["positionAccepted"]
            return result["positionEpoch"]

        phone = open_room(1, 390)
        peer = open_room(2, 1280)
        seat = peer.locator(".seat-card.filled").filter(has_text="好友1").locator(".seat-state")
        count = peer.locator(".room-stat .rs-num").first
        first = change(phone, "enter")
        started = time.monotonic()
        phone.context.set_offline(True)
        expect(seat).to_contain_text("空闲", timeout=15000)
        expect(count).to_have_text("1")
        # Real elapsed time, with enough margin for the viewer's 5 s poll.
        phone.wait_for_timeout(max(0, (WINDOW - 12 - (time.monotonic() - started)) * 1000))
        expect(seat).to_contain_text("空闲")
        expect(seat).to_contain_text("待确认", timeout=30000)
        elapsed = time.monotonic() - started
        print(f"Peer observed pending after {elapsed:.2f} s")
        assert WINDOW - 2 <= elapsed <= WINDOW + 18
        expect(count).to_have_text("0")
        phone.context.set_offline(False)
        phone.evaluate("window.dispatchEvent(new Event('yanshi:presence'))")
        expect(seat).to_contain_text("空闲", timeout=18000)
        expect(count).to_have_text("1")
        desktop = open_room(1, 1024)
        expect(desktop.locator(".visit-toggle")).to_have_text("在此设备接管共学", timeout=15000)
        assert change(desktop, "enter") == first + 1
        phone.evaluate("window.dispatchEvent(new Event('yanshi:presence'))")
        expect(phone.locator(".visit-toggle")).to_have_text("在此设备接管共学", timeout=15000)
        assert change(desktop, "resume") == first + 2
        expect(count).to_have_text("1", timeout=15000)
        assert change(desktop, "leave") == first + 3
        expect(seat).to_contain_text("离线", timeout=15000)
        expect(count).to_have_text("0")
        assert change(desktop, "enter") == first + 4
        expect(seat).to_contain_text("空闲", timeout=15000)
        expect(count).to_have_text("1")
        desktop.evaluate(
            """() => {
                history.pushState({}, '', '/me/data')
                window.dispatchEvent(new PopStateEvent('popstate'))
            }"""
        )
        with desktop.expect_response(lambda res: res.url.endswith("/auth/logout")) as logout:
            desktop.get_by_role("button", name="退出登录", exact=True).click()
        assert logout.value.ok
        ended = time.monotonic()
        desktop.wait_for_url("**/login")
        expect(seat).to_contain_text("离线", timeout=15000)
        expect(count).to_have_text("0")
        print(f"Peer observed logout after {time.monotonic() - ended:.2f} s")


def test_room_same_page_login_switch(client):
    from playwright.sync_api import expect

    with room_browser(client) as (open_room, _, _, _):
        page = open_room(1, 1280)
        address = page.url
        writes = []
        page.on(
            "request",
            lambda req: (
                writes.append(req.url)
                if "/api/v1/rooms" in req.url and req.method != "GET"
                else None
            ),
        )
        draft = page.locator(".msg-input input")
        dialog = page.locator(".cf-mask")
        settings = page.get_by_role("button", name="房间设置", exact=True)

        def switch_to(n):
            # Invoke the normal login action without navigating or remounting the app.
            page.evaluate(
                """async n => {
                    const pinia = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia
                    const auth = pinia._s.get('auth')
                    const generation = auth.sessionGeneration
                    await auth.login('circle-' + n + '@test.com', 'Circle2026!')
                    if (auth.sessionGeneration !== generation + 1) throw Error('Login did not change')
                }""",
                n,
            )
            expect(page.locator(".seat-card.me")).to_contain_text(f"好友{n}", timeout=15000)
            expect(dialog).to_have_count(0)
            expect(page.locator(".room-manage-sheet")).to_have_count(0)
            expect(draft).to_have_value("")
            assert page.url == address
            print(f"Fresh room view after login as member {n}")

        def pending_code_change():
            draft.fill("旧登录未发送的留言")
            settings.click()
            page.locator('.room-manage-sheet input[maxlength="20"]').fill("未保存的房名")
            page.get_by_role("button", name="更换房间码", exact=True).click()
            expect(dialog).to_contain_text("更换房间码")

        pending_code_change()
        switch_to(2)
        draft.fill("成员自己的草稿")
        settings.click()
        page.get_by_role("button", name="退出房间并停止同步").click()
        expect(dialog).to_contain_text("退出这个自习室")
        switch_to(1)
        pending_code_change()
        switch_to(1)
        settings.click()
        expect(page.locator('.room-manage-sheet input[maxlength="20"]')).to_have_value("断线恢复")
        assert not writes, writes


def hold_room_reads(page, rid):
    # Delay delivery, not the server read. The original responses keep
    # their payload, including any fields that expire while in flight.
    page.evaluate(
        """path => {
            const send = window.fetch
            window.held = []
            window.holdReads = true
            window.fetch = async (url, options) => {
                const wait = window.holdReads && url === path
                const response = await send(url, options)
                if (wait) {
                    const {data} = await response.clone().json()
                    await new Promise(release => held.push({data, release}))
                }
                return response
            }
        }""",
        f"/api/v1/rooms/{rid}",
    )


def test_room_sharing_expiry_and_return(client):
    """Hold real room responses to separate local expiry from a successful poll."""
    from playwright.sync_api import expect

    with room_browser(client) as (open_room, rid, owner, peer):
        page = open_room(1, 1280)
        url = f"**/api/v1/rooms/{rid}"
        mine = page.locator(".seat-card.me")
        other = page.locator(".seat-card.filled")
        options = page.locator(".sharing-options")
        dates = {"history_from": "2026-01-01", "history_to": "2026-01-02"}
        for user in (owner, peer):
            granted = grant(client, user, rid, "week", "history", **dates)
            assert granted.is_success, granted.status_code

        def visibility(state):
            # Headless Chromium keeps pages visible. Exercise the document listener
            # explicitly, without changing application state or API responses.
            page.evaluate(
                """state => {
                    Object.defineProperty(document, 'visibilityState', { configurable: true, value: state })
                    document.dispatchEvent(new Event('visibilitychange'))
                }""",
                state,
            )

        hold_room_reads(page, rid)

        def read_short_grants(seconds):
            # Start the clock only when Chromium is ready to make this request.
            started = None

            def shorten(route):
                nonlocal started
                with client.app.state.session_factory() as db:
                    started = time.monotonic()
                    deadline = utcnow() + timedelta(seconds=seconds)
                    for member in db.scalars(select(RoomMember).filter_by(room_id=rid)):
                        member.share_until = deadline
                    db.commit()
                route.continue_()

            page.route(url, shorten, times=1)
            page.evaluate("window.holdReads = false")
            with page.expect_response(lambda res: res.url.endswith(f"/rooms/{rid}")) as read:
                visibility("visible")
            page.evaluate("window.holdReads = true")
            assert read.value.ok and started is not None
            return started

        started = read_short_grants(4)
        expect(other).to_contain_text("2026-01-01")
        expect(mine).to_contain_text("2026-01-01")
        expect(options.locator("input:checked")).to_have_count(2)
        expect(other).not_to_contain_text("2026-01-01", timeout=6000)
        expect(mine).not_to_contain_text("2026-01-01", timeout=1000)
        expect(options.locator("input:checked")).to_have_count(0)
        expect(options).not_to_contain_text("当前授权到")
        expect(options.locator("form")).not_to_be_attached()
        expect(mine.locator(".seat-min")).to_be_visible()
        expect(other.locator(".seat-state")).to_be_visible()
        print(
            f"Four-second grant cleared without a fresh response in {time.monotonic() - started:.2f} s"
        )

        # A new grant may repopulate only its selected fields. Simulate a
        # suspended tab whose pre-hide response is still in flight on return.
        # The browser subtracts the full round trip and can clear its display
        # before the server changes the editable revision. Wait for both server
        # snapshots to expire *after* checking the local deadline. Never retry a PUT.
        for user in (peer, owner):
            deadline = time.monotonic() + 3
            while True:
                sharing = state(client, user, rid)["room"]["sharing"]
                if sharing["remaining_ms"] is None:
                    break
                assert time.monotonic() < deadline, "Server grant did not expire"
                page.wait_for_timeout(50)
            assert sharing["fields"] == [] and sharing["until"] is None
        peer_grant = grant(client, peer, rid, "week")
        assert peer_grant.is_success, peer_grant.status_code
        owner_grant = grant(client, owner, rid, "history", **dates)
        assert owner_grant.is_success, owner_grant.status_code
        started = read_short_grants(9)
        expect(other).to_contain_text("本周")
        expect(other).not_to_contain_text("2026-01-01")
        expect(mine).to_contain_text("2026-01-01")
        page.wait_for_function("held.some(({data}) => 'week_sec' in data.members[1])")
        visibility("hidden")
        expect(other).not_to_contain_text("本周")
        # Let both grants lapse while the last successful poll is held.
        page.wait_for_timeout(max(0, started + 9.2 - time.monotonic()) * 1000)
        count = page.evaluate("held.length")
        visibility("visible")
        expect(mine).not_to_contain_text("2026-01-01", timeout=1000)
        expect(options.locator("input:checked")).to_have_count(0)
        page.wait_for_function("count => held.length > count", arg=count, timeout=5000)
        assert "week_sec" not in page.evaluate("held.at(-1).data.members[1]")
        page.evaluate("held.pop().release()")
        expect(options.locator("form")).to_be_attached()
        page.evaluate("held.forEach(({release}) => release())")
        page.evaluate(
            "() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
        )
        expect(other).not_to_contain_text("本周")
        expect(mine).not_to_contain_text("2026-01-01")
        expect(mine.locator(".seat-min")).to_be_visible()
        print("Fresh read completed before old responses. Expired fields remained absent.")


def test_room_sharing_revoke_during_save(client):
    """One account on two devices. Deliver an old edit only after revocation."""
    from playwright.sync_api import expect

    with room_browser(client) as (open_room, rid, owner, peer):
        assert grant(
            client,
            owner,
            rid,
            "history",
            "week",
            history_from="2026-01-01",
            history_to="2026-01-02",
        ).is_success
        editor = open_room(1, 1280)
        phone = open_room(1, 390)
        path = f"/api/v1/rooms/{rid}/sharing"
        for page in (editor, phone):
            hold_room_reads(page, rid)
            expect(page.locator(".seat-card.me")).to_contain_text("2026-01-01")
            page.locator(".sharing-options summary").click()

        editor.locator('.sharing-options input[value="today"]').check()
        editor.evaluate(
            """path => {
                const send = window.fetch
                window.writes = 0
                window.fetch = async (url, options) => {
                    if (url === path && options.method === 'PUT' && ++window.writes === 1) {
                        await new Promise(resolve => window.sendEdit = resolve)
                    }
                    return send(url, options)
                }
            }""",
            path,
        )
        editor.locator('.sharing-options button[type="submit"]').click()
        editor.wait_for_function("!!window.sendEdit")
        # Hold a real pre-revocation poll on both clients.
        for page in (editor, phone):
            page.wait_for_function("held.length === 1")
            assert "history" in page.evaluate("held[0].data.room.sharing.fields")

        def sharing_write(response):
            return response.url.endswith(path) and response.request.method == "PUT"

        with phone.expect_response(sharing_write) as revoke:
            phone.locator('.sharing-options button[type="button"]').click()
        assert revoke.value.status == 200
        with editor.expect_response(sharing_write) as save:
            editor.evaluate("sendEdit()")
        assert save.value.status == 409
        assert "history" not in state(client, peer, rid)["members"][0]

        for page in (editor, phone):
            # Neither the old poll nor the fresh snapshot has been delivered.
            expect(page.locator(".seat-card.me")).not_to_contain_text("2026-01-01", timeout=2000)
            expect(page.locator(".sharing-options form")).not_to_be_attached()
            expect(page.locator(".seat-card.me .seat-min")).to_be_visible()
            page.wait_for_function("held.length >= 2")
            assert page.evaluate("held[1].data.room.sharing.fields") == []
            page.evaluate("held[1].release()")
            expect(page.locator(".sharing-options form")).to_be_attached()
            expect(page.locator(".sharing-options input:checked")).to_have_count(0)
            page.locator(".sharing-options summary").click()
            page.locator('.sharing-options input[value="subject"]').check()
            page.evaluate("held[0].release()")
            page.evaluate(
                "() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
            )
            expect(page.locator('.sharing-options input[value="subject"]')).to_be_checked()
            expect(page.locator(".sharing-options input:checked")).to_have_count(1)
            expect(page.locator(".seat-card.me")).not_to_contain_text("2026-01-01")
        assert editor.evaluate("writes") == 1
        assert state(client, owner, rid)["room"]["sharing"]["fields"] == []
        print(
            "Revoke 200, delayed edit 409. Both devices rejected the old poll and kept new drafts."
        )


def test_room_lost_revoke_receipt_and_reconnect(client):
    """Commit a real revoke but drop its response, then disconnect the reader."""
    from playwright.sync_api import expect

    with room_browser(client) as (open_room, rid, owner, peer):
        for user in (owner, peer):
            assert grant(
                client, user, rid, "history", history_from="2026-01-01", history_to="2026-01-02"
            ).is_success

        page = open_room(1, 390)
        mine = page.locator(".seat-card.me")
        other = page.locator(".seat-card.filled")
        expect(mine).to_contain_text("2026-01-01")
        expect(other).to_contain_text("2026-01-01")
        receipts = []

        def drop_receipt(route):
            assert route.request.method == "PUT"
            receipts.append(route.fetch().status)
            route.abort("failed")

        page.route(f"**/api/v1/rooms/{rid}/sharing", drop_receipt)
        hold_room_reads(page, rid)
        page.locator(".sharing-options summary").click()
        page.wait_for_function("held.length === 1")
        assert "history" in page.evaluate("held[0].data.room.sharing.fields")
        page.locator('.sharing-options button[type="button"]').click()
        expect(mine).not_to_contain_text("2026-01-01", timeout=2500)
        expect(page.locator(".sharing-options form")).not_to_be_attached()
        expect(page.locator(".visit-toggle")).to_be_disabled()
        assert receipts == [200]
        assert "history" not in state(client, peer, rid)["members"][0]
        page.wait_for_function("held.length >= 2")
        assert page.evaluate("held[1].data.room.sharing.fields") == []
        page.evaluate("held[0].release()")
        expect(page.locator(".sharing-options form")).not_to_be_attached()
        page.evaluate("holdReads = false; held[1].release()")
        expect(page.locator(".sharing-options summary")).to_contain_text("仅状态")
        expect(other).to_contain_text("2026-01-01")

        page.context.set_offline(True)
        expect(other).not_to_contain_text("2026-01-01", timeout=2000)
        expect(page.locator(".room-stat .rs-num").first).to_have_text("待确认")
        expect(page.locator(".visit-toggle")).to_be_disabled()
        expect(mine.locator(".seat-min")).to_be_visible()
        assert grant(client, peer, rid).is_success
        assert "history" not in state(client, owner, rid)["members"][1]
        page.context.set_offline(False)
        expect(page.locator(".visit-toggle")).to_be_enabled(timeout=4000)
        expect(page.locator(".sync-bar")).not_to_be_attached()
        expect(other).not_to_contain_text("2026-01-01")
        assert receipts == [200]


def test_room_transfer_confirmation_and_readback(client):
    from playwright.sync_api import expect

    with room_browser(client) as (open_room, _, _, _):
        owner = open_room(1, 390)
        recipient = open_room(2, 1280)

        def click(page, label):
            page.get_by_role("button", name=label, exact=True).click()

        def check_owner(name):
            for page in (owner, recipient):
                seats = page.locator(".seat-name").filter(has_text="房主")
                expect(seats).to_have_count(1)
                expect(seats).to_contain_text(name)

        check_owner("好友1")
        click(owner, "房间设置")
        old_code = owner.locator(".room-manage-sheet p").filter(has_text="房间码").inner_text()
        click(owner, "转让房主")
        owner.get_by_test_id("confirm-cancel").click()
        expect(owner.locator(".transfer-card")).to_have_count(0)
        for action, actor in [
            ("撤回转让", owner),
            ("拒绝转让", recipient),
            ("接受转让", recipient),
        ]:
            click(owner, "转让房主")
            owner.get_by_test_id("confirm-ok").click()
            expect(owner.locator(".transfer-card")).to_contain_text("好友2")
            recipient.reload(wait_until="domcontentloaded")
            expect(recipient.locator(".transfer-card")).to_contain_text("好友1")
            check_owner("好友1")
            if action == "接受转让":
                click(owner, "房间设置")
                expect(owner.locator(".room-manage-sheet")).to_be_visible()
            click(actor, action)
            actor.get_by_test_id("confirm-ok").click()
            for page in (owner, recipient):
                expect(page.locator(".transfer-card")).to_have_count(0, timeout=15000)
            if action != "接受转让":
                check_owner("好友1")
                click(owner, "房间设置")

        expect(owner.locator(".room-manage-sheet")).to_have_count(0)
        check_owner("好友2")
        for page in (owner, recipient):
            page.reload(wait_until="domcontentloaded")
        check_owner("好友2")
        click(owner, "房间设置")
        expect(owner.locator(".sheet-title")).to_have_text("房间设置")
        expect(owner.locator(".room-manage-sheet")).not_to_contain_text("房间码")
        click(recipient, "房间设置")
        expect(recipient.locator(".sheet-title")).to_have_text("房间管理")
        expect(recipient.locator(".room-manage-sheet")).not_to_contain_text(old_code)
        expect(recipient.locator(".room-manage-sheet")).to_contain_text("复制房间码")


def test_room_transfer_late_offer_after_cancel(client):
    """A second window withdraws the committed offer before the first sees its receipt."""
    from playwright.sync_api import expect

    with room_browser(client) as (open_room, rid, _, _):
        first = open_room(1, 1280)
        other = open_room(1, 390)
        first.evaluate(
            """path => {
                const send = window.fetch
                window.fetch = async (url, options) => {
                    const response = await send(url, options)
                    if (url === path && response.ok) {
                        await new Promise(resolve => window.releaseOffer = resolve)
                    }
                    return response
                }
                const layer = document.querySelector('.toast-layer')
                window.notices = []
                new MutationObserver(() => notices.push(layer.textContent))
                    .observe(layer, {childList: true, subtree: true})
            }""",
            f"/api/v1/rooms/{rid}/transfer",
        )
        first.get_by_role("button", name="房间设置").click()
        offer = first.get_by_role("button", name="转让房主", exact=True)
        offer.click()
        first.get_by_test_id("confirm-ok").click()
        first.wait_for_function("!!window.releaseOffer")
        other.evaluate("window.dispatchEvent(new Event('online'))")
        other.get_by_role("button", name="撤回转让").click()
        other.get_by_test_id("confirm-ok").click()
        expect(other.locator(".transfer-card")).to_have_count(0)
        with first.expect_response(f"**/api/v1/rooms/{rid}") as detail:
            first.evaluate("releaseOffer()")
        assert "transfer" not in detail.value.json()["data"]["room"]
        expect(offer).to_be_enabled()
        expect(first.locator(".transfer-card")).to_have_count(0)
        assert not any("等待对方确认" in text for text in first.evaluate("notices"))
