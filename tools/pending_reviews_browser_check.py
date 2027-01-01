"""#455: drive the built admin client against a disposable SQLite or PostgreSQL API."""

import json
import os
import re
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit
from uuid import UUID

import pytest
from app.models import CommerceOrder, CommerceProduct, CommerceRefund, MarketingClaim
from app.models.system import Audit
from app.tests.postgres_room_browser_check import local_site
from app.tests.test_help import admin_headers
from app.tests.test_marketing import create_campaign
from app.tests.test_operations import h, member
from app.time import utcnow
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import select
from starlette.responses import FileResponse

pytest_plugins = ["app.tests.conftest"]

REFUNDS = "/api/v1/admin/commerce/refunds"

# The first page holds 25 rows. The last insert among the original requests
# is the oldest. All the others share a timestamp across the page boundary.
OLDEST = "Q026"
QUEUE = [OLDEST, *(f"Q{i:03}" for i in range(26))]


def seed_queue(client, admin, uid, refund):
    now = utcnow()
    factory = client.app.state.session_factory
    if refund:
        with factory.begin() as db:
            product = db.scalar(
                select(CommerceProduct).where(CommerceProduct.sku == "vip_monthly")
            )
            order = CommerceOrder(
                order_no="REVIEW-FIXTURE",
                user_id=uid,
                product_id=product.id,
                product_snapshot={"kind": "membership", "days": 30},
                amount_cents=100,
            )
            db.add(order)
            db.flush()
            order_id = order.id
    else:
        campaign_id = create_campaign(client, admin)["id"]

    def request(number, created_at, resolved=False):
        status = "rejected" if resolved else ("requested" if refund else "pending")
        common = {"user_id": uid, "status": status, "created_at": created_at}
        if refund:
            return CommerceRefund(
                refund_no=number,
                order_id=order_id,
                amount_cents=100,
                reason="合成退款",
                **common,
            )
        return MarketingClaim(
            claim_no=number,
            campaign_id=campaign_id,
            idempotency_key=f"review-{number}",
            **common,
        )

    with factory.begin() as db:
        for number in sorted(QUEUE):
            db.add(request(number, now - timedelta(days=2 if number == OLDEST else 1)))
        for i in range(101 if refund else 201):
            db.add(request(f"H{i:03}", now, resolved=True))
    return request("LATE", now)


def check_page(page, rows, expected):
    expect(rows).to_have_text([re.compile(rf"\b{number}\b") for number in expected])
    expect(page.get_by_role("button", name="加载更多待审")).to_have_count(
        1 if len(expected) == 25 else 0
    )


def open_refunds(page, url, total):
    # The tab is rendered only after both the first page and recent history load.
    # Subscribe before navigation so a fast response cannot be missed.
    endpoint = urljoin(url, REFUNDS)
    with (
        page.expect_response(lambda r: r.url.startswith(endpoint + "?")) as first,
        page.expect_response(endpoint) as history,
    ):
        page.goto(url)
    for response in (first.value, history.value):
        assert response.request.method == "GET" and response.ok
    query = parse_qs(urlsplit(first.value.url).query)
    assert query["status"] == ["requested"] and query["paged"] == ["true"]
    assert "after" not in query and "through" not in query
    assert first.value.json()["data"]["total"] == total
    assert len(history.value.json()["data"]) == 100


def open_queue(page, url, refund, total):
    if refund:
        open_refunds(page, url, total)
        entry = page.get_by_role("button", name=re.compile("订单与退款"))
        expect(entry).to_contain_text(f"待办 {total}")
    else:
        page.goto(url)
        entry = page.get_by_role("button", name=re.compile("活动奖励待审"))
        expect(entry.locator("strong")).to_have_text(str(total))
    entry.click()
    title = "退款" if refund else "待审核领取"
    counter = page.locator(".section-title" if refund else "h3").filter(has_text=title)
    expect(counter).to_have_text(f"{title} · 待审 {total}")
    return counter


def is_next_page(request, endpoint):
    url = urlsplit(request.url)
    return (
        request.method == "GET"
        and url.path == endpoint
        and "after" in parse_qs(url.query)
    )


def interrupt_next_page(page, endpoint):
    more = page.get_by_role("button", name="加载更多待审")
    page.context.set_offline(True)
    try:
        with page.expect_event(
            "requestfailed",
            predicate=lambda req: is_next_page(req, endpoint),
        ) as failed:
            more.click()
        assert failed.value.failure
        expect(more).to_be_enabled()
        return parse_qs(urlsplit(failed.value.url).query)
    finally:
        page.context.set_offline(False)


def next_page(page, endpoint, status):
    with page.expect_response(lambda r: is_next_page(r.request, endpoint)) as response:
        page.get_by_role("button", name="加载更多待审").click()
    assert response.value.ok
    query = parse_qs(urlsplit(response.value.url).query)
    assert query["status"] == [status] and query["paged"] == ["true"]
    assert 0 < int(query["after"][0]) <= int(query["through"][0])
    return query


def marketing_details(reviews):
    # Both replies must use the same contract. A missing ID in only one is not legacy.
    tracked = any("request_id" in reply for _, reply in reviews)
    seen = set()
    details = []
    for number, reply in reviews:
        assert reply["code"] == 0
        assert reply["data"]["claim_no"] == number
        assert reply["data"]["status"] == "rejected"
        prefix = ""
        if tracked:
            request_id = reply["request_id"]
            assert isinstance(request_id, str)
            parsed = UUID(request_id)
            assert parsed.version == 4 and str(parsed) == request_id
            assert request_id not in seen
            seen.add(request_id)
            prefix = f"request_id={request_id} "
        details.append(f"{prefix}{number}:reject:rejected")
    return details


@pytest.mark.parametrize(
    "refund,width", [(True, 390), (False, 1280)], ids=["refund", "marketing"]
)
def test_pending_reviews(client, refund, width):
    cfg = client.app.state.settings
    assert cfg.environment == "test" and not cfg.commerce_online_enabled
    dialect = client.app.state.engine.dialect.name
    assert dialect == os.getenv("REVIEW_TEST_DATABASE", "sqlite")
    admin = admin_headers(client)
    user = member(client, admin)
    late = seed_queue(client, admin, user["user"]["id"], refund)
    pending = "requested" if refund else "pending"
    endpoint = REFUNDS if refund else "/api/v1/admin/marketing/claims"
    history = client.get(endpoint, headers=admin).json()["data"]
    assert len(history) == (100 if refund else 200)
    assert all(row["status"] == "rejected" for row in history)
    assert (
        client.get(
            endpoint,
            headers=h(user["access_token"]),
            params={"paged": True, "status": pending},
        ).status_code
        == 403
    )

    start = "/admin/commerce" if refund else "/admin/cockpit"

    @client.app.get(start)
    def page_entry():
        return FileResponse(Path.cwd().parent / "web/dist/index.html")

    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("ROOM_CHROMIUM"))
        try:
            ctx = browser.new_context(
                locale="zh-CN",
                viewport={"width": width, "height": 850},
                service_workers="block",
            )
            # Let Chromium handle local requests, including the offline transition.
            ctx.route(re.compile(rf"^(?!{re.escape(origin)}/)"), lambda r: r.abort())
            login = ctx.request.post(
                origin + "/api/v1/auth/login",
                data={"email": cfg.admin_email, "password": cfg.admin_password},
            )
            assert login.ok
            actor = login.json()["data"]["user"]
            page = ctx.new_page()
            page.add_init_script(
                "localStorage.setItem('yanshi:session', JSON.stringify("
                + json.dumps(actor)
                + "))"
            )
            counter = open_queue(page, origin + start, refund, 27)
            rows = page.locator(".row").filter(
                has=page.get_by_role("button", name="驳回", exact=True)
            )
            check_page(page, rows, QUEUE[:25])
            interrupted = interrupt_next_page(page, endpoint)
            expect(counter).to_contain_text("待审 27")
            check_page(page, rows, QUEUE[:25])
            retried = next_page(page, endpoint, pending)
            assert retried == interrupted
            check_page(page, rows, QUEUE)
            rows.first.get_by_role("button", name="驳回", exact=True).click()
            confirm = page.get_by_role("button", name="确认驳回", exact=True)
            if refund:
                confirm.click()
            else:
                with page.expect_response(
                    lambda r: (
                        r.request.method == "POST"
                        and r.url == f"{origin}{endpoint}/{OLDEST}/review"
                    )
                ) as first_review:
                    confirm.click()
                assert first_review.value.ok
                first_reply = first_review.value.json()
            expect(counter).to_contain_text("待审 26")
            check_page(page, rows, QUEUE[1:26])

            # Insert between pages. The current snapshot must
            # not absorb new work. A fresh visit must include it exactly once.
            with client.app.state.session_factory.begin() as db:
                db.add(late)
            next_page(page, endpoint, pending)
            check_page(page, rows, QUEUE[1:])
            open_queue(page, origin + start, refund, 27)
            check_page(page, rows, QUEUE[1:26])
            next_page(page, endpoint, pending)
            check_page(page, rows, [*QUEUE[1:], "LATE"])

            # A second admin session resolves the cursor itself between requests.
            # The browser must replace stale rows before appending the next page.
            open_queue(page, origin + start, refund, 27)
            check_page(page, rows, QUEUE[1:26])
            cursor = QUEUE[25]
            changed = client.post(
                f"{endpoint}/{cursor}/review",
                headers=admin,
                json={"decision": "reject", "note": "合成并发审核"},
            )
            assert changed.is_success
            next_page(page, endpoint, pending)
            expect(counter).to_contain_text("待审 26")
            remaining = [*QUEUE[1:25], QUEUE[26], "LATE"]
            check_page(page, rows, remaining[:25])
            next_page(page, endpoint, pending)
            check_page(page, rows, remaining)
        finally:
            browser.close()

    with client.app.state.session_factory() as db:
        if refund:
            action = "commerce.refund.review"
            details = [f"{number}:reject" for number in (OLDEST, cursor)]
            row = db.query(CommerceRefund).filter_by(refund_no=OLDEST).one()
            assert row.reviewer_id == actor["id"]
        else:
            action = "admin.marketing.claim_review"
            details = marketing_details(
                [(OLDEST, first_reply), (cursor, changed.json())]
            )
            row = db.query(MarketingClaim).filter_by(claim_no=OLDEST).one()
            assert row.reviewed_by == actor["id"]
        assert row.status == "rejected"
        audits = db.query(Audit).filter_by(action=action).order_by(Audit.id).all()
        assert [(a.actor_id, a.detail) for a in audits] == [
            (actor["id"], detail) for detail in details
        ]
