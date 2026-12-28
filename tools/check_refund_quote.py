"""用隔离沙箱验证两笔历史退款后的申请与刷新。"""

import os

from check_release_ui import ADMIN, LEARNER, conftest, server
from playwright.sync_api import expect, sync_playwright


def main():
    from app.tests.test_commerce import _make_paid_sandbox_membership, h
    from app.tests.test_refund_quote import seed_history

    state = {}

    def prepare(client):
        admin = h(conftest.login(client, *ADMIN)["access_token"])
        buyer = h(conftest.login(client, *LEARNER)["access_token"])
        assert client.put(
            "/api/v1/admin/commerce/config",
            headers=admin,
            json={"payment_mode": "sandbox"},
        ).is_success
        order = _make_paid_sandbox_membership(client, admin, buyer, "quote-browser")
        seed_history(client)
        state["order"] = order["order_no"]

    with server(prepare) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        ctx = browser.new_context(
            base_url=origin,
            service_workers="block",
            viewport={"width": 320, "height": 800},
        )
        ctx.route(
            "**/*",
            lambda r: (
                r.continue_() if r.request.url.startswith(origin + "/") else r.abort()
            ),
        )
        assert ctx.request.post(
            "/api/v1/auth/login", data={"email": LEARNER[0], "password": LEARNER[1]}
        ).ok
        page = ctx.new_page()
        page.add_init_script("sessionStorage.setItem('yanshi:brand-opening:v2','seen')")
        page.goto("/orders/" + state["order"])
        card = page.locator(".pay-card")
        expect(card).to_contain_text("¥14.00", timeout=15000)
        expect(card).to_contain_text("¥5.00")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        card.get_by_label("退款原因").fill("核对历史订单")
        with page.expect_response("**/api/v1/commerce/refunds") as result:
            card.get_by_text("提交退款申请").click()
        assert result.value.ok and result.value.json()["data"]["amount_cents"] == 1400
        expect(card).to_contain_text("已有退款申请")
        page.reload()
        expect(card).to_contain_text("已有退款申请", timeout=15000)
        expect(page.locator(".refund-item")).to_have_count(3)
        expect(card.locator("textarea")).to_have_count(0)
        browser.close()
        print("320px，历史退款两笔，按剩余金额提交一次，刷新仍为待审核")


if __name__ == "__main__":
    main()
