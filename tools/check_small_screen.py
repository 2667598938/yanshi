"""A21 / A26 browser checks with synthetic rooms, tasks and a failed avatar."""

import os

from check_release_ui import server
from playwright.sync_api import expect, sync_playwright


def main():
    from app.models import User
    from app.tests.test_room_sharing import account, admin, join, room

    fixture = {}

    def prepare(client):
        root = admin(client)
        uid, owner = account(client, root, 51)
        peer_id, peer = account(client, root, 52)
        group = room(client, owner)
        join(client, peer, group)
        with client.app.state.session_factory() as db:
            for i in (uid, peer_id):
                db.get(User, i).onboarding_state = "skipped"
            db.get(User, uid).avatar_key = "synthetic-avatar"
            db.commit()
        fixture["room"] = f"/rooms/{group['id']}"

    failures = []
    with server(prepare) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        try:
            for actor, length in ((51, 72), (52, 120)):
                ctx = browser.new_context(
                    base_url=origin,
                    viewport={"width": 320, "height": 568},
                    reduced_motion="reduce",
                    service_workers="block",
                )
                ctx.route(
                    "**/*",
                    lambda route: (
                        route.continue_()
                        if route.request.url.startswith(origin + "/")
                        else route.abort()
                    ),
                )
                ctx.route(
                    "**/attachments/view?*synthetic-avatar*",
                    lambda r: r.fulfill(status=503, body="synthetic"),
                )
                assert ctx.request.post(
                    "/api/v1/auth/login",
                    data={
                        "email": f"circle-{actor}@test.com",
                        "password": "Circle2026!",
                    },
                ).ok
                page = ctx.new_page()
                page.set_default_timeout(10000)
                page.add_init_script(
                    "sessionStorage.setItem('yanshi:brand-opening:v2','seen')"
                )
                page.goto("/")
                title = "研" * length
                page.get_by_placeholder("添加今日任务").fill(title)
                page.get_by_role("button", name="添加任务", exact=True).click()
                expect(page.locator(".lead-copy h2")).to_have_text(title)
                page.evaluate("document.fonts.ready")
                page.evaluate("window.scrollTo(0,0)")
                page.wait_for_timeout(400)
                button = page.locator(".start-focus")
                hit = button.evaluate("""el => {
                  const rect=el.getBoundingClientRect(), y=rect.top+rect.height/2
                  const target=document.elementFromPoint(rect.x+rect.width/2,y)
                  return {y,hit:el.contains(target),overflow:document.documentElement.scrollWidth-innerWidth}
                }""")
                print(length, hit, flush=True)
                if not hit["hit"] or hit["overflow"] > 1:
                    failures.append(length)
                else:
                    button.click()
                    expect(page.locator(".start-btn")).to_be_visible()
                if actor == 52:
                    page.goto(fixture["room"])
                    avatar = page.locator(".seat-avatar").first
                    expect(avatar).to_be_attached()
                    page.get_by_role("button", name="房间设置").click()
                    sheet = page.locator(".room-manage-sheet")
                    expect(sheet).to_be_visible()
                    page.wait_for_timeout(5500)
                    if not sheet.is_visible():
                        failures.append("成员弹窗轮询关闭")
                    if not avatar.evaluate("el=>el.naturalWidth>0"):
                        failures.append("头像未降级")
                ctx.close()
        finally:
            browser.close()
    assert not failures, failures
    print("小屏主操作、成员设置和头像回退均通过")


if __name__ == "__main__":
    main()
