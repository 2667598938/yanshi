"""Old pending rows must remain reachable independently of recent history."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import CommerceOrder, CommerceProduct, CommerceRefund, MarketingClaim
from app.tests.test_help import admin_headers
from app.tests.test_marketing import create_campaign
from app.tests.test_operations import h, member
from app.time import utcnow

CASES = [
    (CommerceRefund, "commerce/refunds", "refund_no", "requested", 100),
    (MarketingClaim, "marketing/claims", "claim_no", "pending", 200),
]


def fill(client, admin, uid, model, waiting, limit):
    now = utcnow()
    if model == MarketingClaim:
        campaign = create_campaign(client, admin)
    with client.app.state.session_factory.begin() as db:
        if model == CommerceRefund:
            product = db.scalar(select(CommerceProduct).where(CommerceProduct.sku == "vip_monthly"))
            order = CommerceOrder(
                order_no="ORDER-FIXTURE",
                user_id=uid,
                product_id=product.id,
                product_snapshot={"kind": "membership", "days": 30},
                amount_cents=100,
            )
            db.add(order)
            db.flush()
        for n in range(limit + 5):
            fields = dict(
                user_id=uid,
                status=waiting if n < 4 else "rejected",
                created_at=now - timedelta(days=1) if n < 4 else now,
            )
            if model == CommerceRefund:
                row = model(
                    refund_no=f"R{n}",
                    order_id=order.id,
                    amount_cents=100,
                    reason="合成退款",
                    **fields,
                )
            else:
                row = model(
                    claim_no=f"R{n}",
                    campaign_id=campaign["id"],
                    idempotency_key=f"synthetic-{n}",
                    **fields,
                )
            db.add(row)


@pytest.mark.parametrize("model,path,field,waiting,limit", CASES)
def test_pending_pages(client, model, path, field, waiting, limit):
    admin = admin_headers(client)
    user = member(client, admin)
    fill(client, admin, user["user"]["id"], model, waiting, limit)
    url = "/api/v1/admin/" + path
    old = client.get(url, headers=admin).json()["data"]
    assert len(old) == limit and not any(item["status"] == waiting for item in old)
    params = {"paged": True, "status": waiting, "limit": 2}
    assert client.get(url, headers=h(user["access_token"]), params=params).status_code == 403
    first = client.get(url, headers=admin, params=params).json()["data"]
    assert isinstance(first, dict)
    assert first["total"] == 4 and [x[field] for x in first["items"]] == ["R0", "R1"]
    with client.app.state.session_factory.begin() as db:
        # Both the cursor row and an unseen row are resolved while another request arrives.
        rows = db.scalars(select(model).order_by(model.id).limit(3)).all()
        rows[1].status = rows[2].status = "rejected"
        extra = dict(user_id=rows[0].user_id, status=waiting)
        if model == CommerceRefund:
            row = model(
                refund_no="NEW",
                order_id=rows[0].order_id,
                amount_cents=100,
                reason="合成新增",
                **extra,
            )
        else:
            row = model(
                claim_no="NEW",
                campaign_id=rows[0].campaign_id,
                idempotency_key="synthetic-new",
                **extra,
            )
        db.add(row)
    page = client.get(
        url,
        headers=admin,
        params={**params, "after": first["next_after"], "through": first["through"]},
    ).json()["data"]
    assert [x[field] for x in page["items"]] == ["R3"]
    assert page["next_after"] is None
    assert page["total"] == 2
    fresh = client.get(url, headers=admin, params={**params, "limit": 10}).json()["data"]
    assert fresh["total"] == 3 and [x[field] for x in fresh["items"]] == ["R0", "R3", "NEW"]
    for invalid in (
        {"limit": 0},
        {"limit": 101},
        {"after": -1},
        {"after": first["next_after"]},
        {"status": "unknown"},
    ):
        assert client.get(url, headers=admin, params={**params, **invalid}).status_code == 400
