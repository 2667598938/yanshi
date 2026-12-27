"""合成支付隔离联调。模拟无回执，后台只查原单。"""

import os
from unittest.mock import patch

from check_release_ui import ADMIN, server, unlock
from playwright.sync_api import expect, sync_playwright


def main():
    from app.models import CommerceLedger
    from app.modules.commerce.services import payment_adapters
    from app.tests.test_refund_integrity import paid_order, payment, submit

    state = {}
    calls = []

    class Stub:
        def create_refund(self, *args):
            calls.append("send")
            raise payment_adapters.PaymentError("synthetic timeout")

        def query_refund(self, rid):
            assert rid == state["number"]
            calls.append("query")
            return payment_adapters.RefundResult(
                "wechat", rid, "synthetic", "success", 1900, {}
            )

    def prepare(client):
        _, buyer, body = paid_order(client)
        state["factory"] = client.app.state.session_factory
        with state["factory"].begin() as db:
            payment(db).provider = "wechat"
        state["number"] = submit(client, buyer, body)

    expect.set_options(timeout=20000)
    with (
        server(prepare) as origin,
        patch.object(payment_adapters, "adapter_for", lambda *_: Stub()),
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        ctx = browser.new_context(
            base_url=origin,
            service_workers="block",
            reduced_motion="reduce",
            viewport={"width": 390, "height": 844},
        )
        ctx.route(
            "**/*",
            lambda r: (
                r.continue_() if r.request.url.startswith(origin + "/") else r.abort()
            ),
        )
        login = ctx.request.post(
            "/api/v1/auth/login", data={"email": ADMIN[0], "password": ADMIN[1]}
        )
        unlock(ctx, origin, login)
        page = ctx.new_page()
        page.add_init_script("sessionStorage.setItem('yanshi:brand-opening:v2','seen')")
        page.goto("/admin/commerce")
        row = page.locator(".row").filter(has_text=state["number"])
        row.get_by_role("button", name="通过", exact=True).click()
        expect(row).to_contain_text("退款结果待核对")
        expect(row.get_by_role("button")).to_have_count(1)
        row.get_by_role("button", name="同步渠道结果").click()
        expect(row).to_contain_text("success")
        assert calls == ["send", "query"]
        with state["factory"]() as db:
            assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2
        print("模拟渠道无回执，后台只提供查单，确认后两条冲正、一次提交")
        browser.close()


if __name__ == "__main__":
    main()
