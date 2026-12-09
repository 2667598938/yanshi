"""Verify issue #204 without merchant credentials or real payments."""

import json
import os
import secrets
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3000")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-payment-availability"))
OUTPUT.mkdir(parents=True, exist_ok=True)


def data(response):
    assert response.ok, (response.url.split("?")[0], response.status)
    return response.json()["data"]


with sync_playwright() as p:
    admin = p.request.new_context(base_url=ORIGIN + "/api/v1/")
    login = data(admin.post("auth/login", data={
        "email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"],
    }))
    admin_headers = {"Authorization": "Bearer " + login["access_token"]}
    config = data(admin.get("admin/commerce/config", headers=admin_headers))
    assert config["online_enabled"] is False
    assert not config["wechat_configured"] and not config["alipay_configured"]

    def mode(value):
        data(admin.put("admin/commerce/config", headers=admin_headers, data={"payment_mode": value}))

    member = {"email": f"payment-{secrets.token_hex(4)}@example.test",
              "password": secrets.token_urlsafe(18), "nickname": "订单状态验收"}
    data(admin.post("admin/members", headers=admin_headers, data=member))
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    account = data(context.request.post(ORIGIN + "/api/v1/auth/login", data={
        "email": member["email"], "password": member["password"],
    }))
    headers = {"Authorization": "Bearer " + account["access_token"]}
    mode("sandbox")
    order = data(context.request.post(ORIGIN + "/api/v1/commerce/orders", headers=headers, data={
        "sku": "vip_monthly", "idempotency_key": "smoke-" + secrets.token_hex(8),
    }))
    order_route = f"/orders/{order['order_no']}"
    order_api = f"/api/v1/commerce{order_route}"
    assert order["status"] == "pending"

    page = context.new_page()
    errors, payment_requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: payment_requests.append(request.method)
            if request.method == "POST" and request.url.endswith(order_api + "/pay") else None)
    cases = []
    for provider, name in (("wechat", "微信支付"), ("alipay", "支付宝支付")):
        mode(provider)
        page.goto(ORIGIN + "/vip")
        expect(page.locator(".plan-closed").first).to_be_visible()
        expect(page.locator(".buy-btn")).to_have_count(0)
        page.goto(ORIGIN + order_route)
        expect(page.locator(".status")).to_have_text("待支付")
        expect(page.locator(".pay-card")).to_contain_text(name + "暂未开放")
        expect(page.locator(".pay-card .primary")).to_have_count(0)
        current = data(context.request.get(ORIGIN + order_api, headers=headers))
        assert current["paid_at"] is None and current["payments"] == []
        assert current["status"] == current["payment_status"] == "pending"
        cases.append({"mode": provider, "pending": True, "paymentRecords": 0})
        page.screenshot(path=OUTPUT / f"{provider}-closed.png")
    assert not payment_requests

    mode("manual")
    page.goto(ORIGIN + order_route)
    expect(page.locator(".pay-card")).to_contain_text("在线购买尚未开放")
    expect(page.locator(".pay-card .primary")).to_have_count(0)
    page.goto(ORIGIN + "/vip")
    with page.expect_response("**/api/v1/commerce/manual-orders") as manual:
        page.get_by_role("button", name="人工购买", exact=True).first.click()
    assert data(manual.value)["status"] == "awaiting_contact"
    page.wait_for_url("**/manual-orders/*")

    mode("sandbox")
    page.goto(ORIGIN + order_route)
    with page.expect_response("**" + order_api + "/sandbox-pay") as sandbox:
        page.get_by_role("button", name="沙箱模拟支付").click()
    assert data(sandbox.value)["status"] == "fulfilled"
    expect(page.locator(".status")).to_have_text("已开通")
    assert len(payment_requests) == 1
    mode("manual")
    assert not errors, errors
    report = {"browser": browser.version, "closedModeCases": cases,
              "manualOrderAwaitingContact": True, "sandboxOrderFulfilled": True,
              "closedModePayRequests": 0, "pageErrors": errors}
    (OUTPUT / "run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
