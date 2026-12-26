"""Check both sides of a room handover through two isolated Chromium sessions.

Uses only a disposable local database. Run after building web/dist.
"""

import os
from datetime import timedelta

from check_release_ui import server
from playwright.sync_api import expect, sync_playwright


def main():
    from app.models import User
    from app.models.room import RoomTransfer
    from app.tests.test_room_sharing import account, admin, join, room
    from app.time import utcnow

    fixture = {}

    def prepare(client):
        owner = admin(client)
        aid, first = account(client, owner, 41)
        bid, second = account(client, owner, 42)
        group = room(client, first)
        join(client, second, group)
        factory = client.app.state.session_factory
        with factory() as db:
            for uid in (aid, bid):
                db.get(User, uid).onboarding_state = "skipped"
            db.commit()
        fixture.update(factory=factory, path=f"/rooms/{group['id']}")

    with server(prepare) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        errors = []

        def learner(index, width):
            ctx = browser.new_context(
                base_url=origin,
                viewport={"width": width, "height": 860},
                service_workers="block",
                reduced_motion="reduce",
            )
            ctx.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(origin + "/")
                    else route.abort()
                ),
            )
            login = ctx.request.post(
                "/api/v1/auth/login",
                data={"email": f"circle-{index}@test.com", "password": "Circle2026!"},
            )
            assert login.ok
            page = ctx.new_page()
            page.set_default_timeout(12000)
            page.add_init_script(
                "sessionStorage.setItem('yanshi:brand-opening:v2','seen')"
            )
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on(
                "response",
                lambda r: errors.append(str(r.status)) if r.status >= 500 else None,
            )
            return page

        def enter(page):
            page.goto(fixture["path"])
            expect(page.get_by_role("button", name="房间设置")).to_be_visible()
            assert page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth + 1"
            )

        def confirm(page, label):
            page.get_by_role("button", name=label, exact=True).click()
            page.get_by_test_id("confirm-ok").click()

        try:
            giver, recipient = learner(41, 1366), learner(42, 390)
            for action in ("撤回邀请", "拒绝邀请", "过期", "接任房主"):
                enter(giver)
                giver.get_by_role("button", name="房间设置").click()
                confirm(giver, "转让房主")
                expect(giver.locator(".room-transfer")).to_contain_text(
                    "等待对方接任房主"
                )
                enter(recipient)
                expect(recipient.locator(".room-transfer")).to_contain_text(
                    "收到房主转让邀请"
                )
                if action == "过期":
                    # Simulate reaching the deadline exclusively in this fixture.
                    with fixture["factory"]() as db:
                        record = db.query(RoomTransfer).filter_by(closed_at=None).one()
                        assert record.deadline - utcnow() > timedelta(hours=23)
                        record.deadline = utcnow() - timedelta(seconds=1)
                        db.commit()
                    enter(recipient)
                else:
                    actor = giver if action == "撤回邀请" else recipient
                    confirm(actor, action)
                    expect(actor.locator(".room-transfer")).to_have_count(0)
                for page in (giver, recipient):
                    enter(page)
                    expect(page.locator(".room-transfer")).to_have_count(0)
                    page.get_by_role("button", name="房间设置").click()
                    is_owner = (page is recipient) == (action == "接任房主")
                    title = "房间管理" if is_owner else "房间设置"
                    expect(
                        page.locator(".room-manage-sheet .sheet-title")
                    ).to_have_text(title)
                    expect(page.locator(".manage-members")).to_have_count(int(is_owner))
                print(action, "passed", flush=True)
            assert not errors, errors
        finally:
            browser.close()


if __name__ == "__main__":
    main()
