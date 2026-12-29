"""Opt-in legacy discount checks against the built web client and a local test server."""

import os
from pathlib import Path

from sqlalchemy import select
from starlette.responses import FileResponse

from app.models import (
    CommerceLedger,
    CommerceManualLedger,
    CommerceManualOrder,
    CommerceOrder,
    CommercePayment,
    MarketingCoupon,
)
from app.services.coupon import INVALID_DISCOUNT_MESSAGE
from app.tests.conftest import login
from app.tests.postgres_room_browser_check import local_site
from app.tests.test_order_coupons import LEGACY_TERMS, coupon_status, discount_coupon, h, member

EMAIL = "historical@test.com"
BASE = "/api/v1/commerce/"
CHANNELS = (("manual", "manual-orders"), ("sandbox", "orders"))


def _billing_rows(client):
    # Check changes to existing rows as well as accidental inserts.
    with client.app.state.session_factory() as db:
        return {
            model.__tablename__: db.execute(select(model.__table__).order_by(model.id)).all()
            for model in (
                CommerceManualOrder,
                CommerceOrder,
                CommercePayment,
                CommerceManualLedger,
                CommerceLedger,
                MarketingCoupon,
            )
        }


def _channel(client, admin, mode):
    assert client.put(
        "/api/v1/admin/commerce/config", headers=admin, json={"payment_mode": mode}
    ).is_success


def _open(browser, origin, email, password, width):
    context = browser.new_context(
        viewport={"width": width, "height": 900}, locale="zh-CN", service_workers="block"
    )
    context.route(
        "**/*",
        lambda route: (
            route.continue_() if route.request.url.startswith(origin + "/") else route.abort()
        ),
    )
    assert context.request.post(
        origin + "/api/v1/auth/login", data={"email": email, "password": password}
    ).ok
    page = context.new_page()
    page.set_default_timeout(15000)
    return page


def _checkout(page, origin, client, user, endpoint, bad, good):
    from playwright.sync_api import expect

    page.goto(origin + "/vip", wait_until="domcontentloaded")
    field = page.get_by_label("折扣券代码")
    expect(field).to_be_visible(timeout=15000)
    expect(page.locator(".coupon-empty").filter(has_text=bad)).to_contain_text(
        INVALID_DISCOUNT_MESSAGE
    )
    expect(page.locator(".coupon-chips")).not_to_contain_text(bad)
    expect(page.locator(".coupon-chips")).to_contain_text(good)
    product = page.locator(".plan-card .benefit-row").filter(has_text="¥19.00")
    preview = product.get_by_role("button", name="看实付")
    before = _billing_rows(client)
    field.fill(bad)
    for _ in range(2):
        with page.expect_response("**/api/v1/commerce/quotes") as quote:
            preview.click()
        assert quote.value.status == 409 and quote.value.json()["code"] == 40908
        assert quote.value.json()["message"] == INVALID_DISCOUNT_MESSAGE
        expect(field).to_have_value(bad)
        expect(page.locator("#order-review")).to_have_count(0)
        direct = client.post(
            BASE + endpoint,
            headers=user,
            json={"sku": "vip_monthly", "idempotency_key": "bad-" + endpoint, "coupon_code": bad},
        )
        assert direct.status_code == 409 and direct.json()["code"] == 40908
        assert _billing_rows(client) == before

    # Correct the same input without reloading, confirm the displayed total and
    # cancel before any payment is initiated.
    field.fill(good)
    preview.click()
    review = page.locator("#order-review")
    for text in (good, "¥19.00", "¥3.80", "¥15.20"):
        expect(review).to_contain_text(text)
    assert coupon_status(client, user, good)["status"] == "active"
    with page.expect_response("**" + BASE + endpoint) as submitted:
        review.get_by_role("button", name="确认下单").click()
    assert submitted.value.ok
    order = submitted.value.json()["data"]
    assert order["coupon_code"] == good and order["discount_cents"] == 380
    assert order["original_amount_cents"] == 1900 and order["amount_cents"] == 1520
    assert coupon_status(client, user, good)["status"] == "locked"
    cancel = "取消订单" if endpoint == "orders" else "取消这笔人工订单"
    with page.expect_response(
        "**" + BASE + endpoint + "/" + order["order_no"] + "/cancel"
    ) as result:
        page.get_by_role("button", name=cancel, exact=True).click()
    assert result.value.ok
    assert coupon_status(client, user, good)["status"] == "active"
    assert coupon_status(client, user, bad)["status"] == "unavailable"


def check_checkout(client, admin, user, owner_id, bad, good, history):
    """Exercise the same UI on either a migrated historical DB or the CI fixture."""
    from playwright.sync_api import expect, sync_playwright

    assert client.put(
        "/api/v1/users/me", headers=user, json={"onboarding_state": "done"}
    ).is_success

    @client.app.get("/vip")
    @client.app.get("/activities")
    @client.app.get("/admin/marketing")
    def page_entry():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ROOM_CHROMIUM"))
        try:
            buyer = _open(browser, origin, EMAIL, "Friend2028", 390)
            buyer.goto(origin + "/activities", wait_until="domcontentloaded")
            unusable = buyer.locator(".coupon").filter(has_text=bad)
            expect(unusable).to_contain_text(INVALID_DISCOUNT_MESSAGE, timeout=15000)
            expect(unusable.get_by_role("button")).to_have_count(0)
            expect(buyer.locator(".coupon").filter(has_text=good)).to_contain_text("20%")
            for mode, endpoint in CHANNELS:
                _channel(client, admin, mode)
                _checkout(buyer, origin, client, user, endpoint, bad, good)
            operator = _open(browser, origin, "admin@test.com", "Admin2028", 1280)
            operator.goto(origin + "/admin/marketing", wait_until="domcontentloaded")
            for code in (bad, good):
                card = operator.locator(".card.row").filter(has_text=code)
                expect(card).to_contain_text(f"用户 #{owner_id}", timeout=15000)
                if code == bad:
                    expect(card).to_contain_text("请核对原活动和领取记录")
                    card.get_by_role("button", name="撤销").click()
                    dialog = operator.get_by_role("dialog")
                    expect(dialog).to_contain_text(bad)
                    expect(dialog).to_contain_text(f"用户 #{owner_id}")
                    operator.get_by_test_id("confirm-cancel").click()
                    expect(dialog).to_have_count(0)
                    assert coupon_status(client, user, bad)["status"] == "unavailable"
        finally:
            browser.close()

    for mode, endpoint in CHANNELS:
        row = client.get(BASE + endpoint + "/" + history[mode], headers=user).json()["data"]
        assert row["amount_cents"] == row["original_amount_cents"] == 1900
        assert row["discount_cents"] == 0


def test_legacy_coupon_checkout_and_owner(client):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    buyer = member(client, admin, EMAIL)
    user = h(buyer["access_token"])
    bad = discount_coupon(client, admin, user, "old_missing_terms")
    good = discount_coupon(client, admin, user, "old_explicit_terms")
    with client.app.state.session_factory() as db:
        db.scalar(select(MarketingCoupon).filter_by(code=bad)).value = LEGACY_TERMS
        db.commit()
    history = {}
    for mode, endpoint in CHANNELS:
        _channel(client, admin, mode)
        order = client.post(
            BASE + endpoint,
            headers=user,
            json={
                "sku": "vip_monthly",
                "idempotency_key": "original-" + endpoint,
            },
        )
        assert order.is_success
        history[mode] = order.json()["data"]["order_no"]
    check_checkout(client, admin, user, buyer["user"]["id"], bad, good, history)
