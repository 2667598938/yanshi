"""合成支付隔离联调。模拟无回执，后台只查原单。"""

import os
from datetime import timedelta
from unittest.mock import patch

from check_release_ui import ADMIN, server, unlock
from playwright.sync_api import expect, sync_playwright


def main():
    from app.models import CommerceLedger, CommerceOrder, CommerceRefund, User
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
        approve = row.get_by_role("button", name="通过", exact=True)
        expect(approve).to_be_enabled()
        with state["factory"].begin() as db:
            db.query(CommerceLedger).filter_by(account="cash").one().amount_cents -= 1
        page.reload()
        expect(row).to_contain_text("请人工对账")
        expect(approve).to_be_disabled()
        assert calls == []
        with state["factory"].begin() as db:
            db.query(CommerceLedger).filter_by(account="cash").one().amount_cents += 1
        page.reload()
        approve.click()
        expect(row).to_contain_text("退款结果待核对")
        expect(row.get_by_role("button")).to_have_count(1)
        with state["factory"].begin() as db:
            db.query(CommerceRefund).one().reviewed_at -= timedelta(days=8)
            uid = db.query(CommerceOrder).one().user_id
            original = db.get(User, uid).vip_until
            db.get(User, uid).vip_until = original + timedelta(days=30)
        page.reload()
        expect(page.get_by_text("未从净额扣除", exact=False)).to_contain_text(
            "1 笔共 ¥19.00"
        )
        page.get_by_role("button", name="渠道待确认满 7 天").click()
        expect(row).to_contain_text("会员期已变化")
        expect(row).to_contain_text("原订单")
        expect(row.get_by_role("button")).to_have_count(1)
        page.get_by_role("button", name="查看全部退款").click()
        expect(page.get_by_role("button", name="渠道待确认满 7 天")).to_be_visible()
        row.get_by_role("button", name="同步渠道结果").click()
        expect(row).to_contain_text("渠道已退款，原权益待核对")
        expect(page.get_by_text("未从净额扣除", exact=False)).to_have_count(0)
        page.reload()
        page.get_by_role("button", name="仅看待核对权益").click()
        expect(page.get_by_role("button", name="查看全部退款")).to_be_visible()
        expect(row.get_by_role("button")).to_have_count(1)
        with state["factory"].begin() as db:
            assert db.get(User, uid).vip_until == original + timedelta(days=30)
            assert db.query(CommerceLedger).filter_by(direction="debit").count() == 0
            db.get(User, uid).vip_until = original
        row.get_by_role("button", name="重新核对原权益").click()
        expect(page.get_by_text("没有待核对的权益差异")).to_be_visible()
        page.get_by_role("button", name="查看全部退款").click()
        expect(row).to_contain_text("success")
        assert calls == ["send", "query"]
        with state["factory"]() as db:
            assert db.query(CommerceLedger).filter_by(direction="debit").count() == 2
        print(
            "模拟渠道无回执，查单确认后跨期差异可回查。仅一次提交、一次查单、原期恢复后两条冲正"
        )
        browser.close()


if __name__ == "__main__":
    main()
