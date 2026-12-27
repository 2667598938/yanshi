"""首发人工收款、订单及活动的隔离 HTTP 回归。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import select

from app.models import Attachment, Audit, CommerceOrder, MarketingCampaign, MarketingClaim, Message
from app.modules.commerce.routes import commerce as orders
from app.modules.operations.routes import marketing as campaigns
from app.tests.test_attachment import upload
from app.tests.test_group_v1 import headers
from app.tests.test_marketing import create_campaign, h, member, publish
from app.time import utcnow

ROOT = "/api/v1/marketing/campaigns"
ADMIN = "/api/v1/admin/marketing/campaigns"
ORDERS = "/api/v1/commerce/orders"
MANUAL = "/api/v1/commerce/manual-orders"
MODE = "/api/v1/admin/commerce/config"


def buyer(client, admin, name="owner"):
    return h(member(client, admin, f"phase-{name}@test.invalid")["access_token"])


def no_audit(*args, **kwargs):
    raise RuntimeError("audit unavailable")


def order(key):
    return {"sku": "vip_monthly", "idempotency_key": "phase-order-" + key}


def test_reclaim_keeps_manual_receipt_and_contact_snapshot(client):
    from app.tests.test_contact_windows import ROOT as CONTACTS
    from app.tests.test_contact_windows import create

    admin = headers(client)
    owner = buyer(client, admin)
    base = "/api/v1/attachments"
    qr = upload(client, base + "/image", admin, "ops").json()["data"]["key"]
    contact = create(client, admin, channel="wechat_qr", qr_key=qr, placements=["vip"])
    row = client.post(MANUAL, headers=owner, json=order("proof")).json()["data"]
    assert row["contacts"][0]["qr_key"] == qr
    assert client.patch(
        f"{CONTACTS}/{contact['id']}", headers=admin, json={"qr_key": ""}
    ).is_success
    key, orphan = [
        upload(client, base + "/image", owner, "proof").json()["data"]["key"] for _ in range(2)
    ]
    path = f"{MANUAL}/{row['order_no']}"
    assert client.post(path + "/proof", headers=owner, json={"proof_keys": [key]}).is_success
    with client.app.state.session_factory.begin() as db:
        for image in db.scalars(select(Attachment)):
            image.created_at = utcnow() - timedelta(days=2)
    counts = [
        client.get(base + "/storage", headers=u).json()["data"]["orphan_count"]
        for u in (owner, admin)
    ]
    deleted = [
        client.post(base + "/reclaim", headers=u).json()["data"]["deleted"] for u in (owner, admin)
    ]
    assert (counts, deleted) == ([1, 0], [1, 0])
    for actor in (owner, admin):
        assert client.get(base + "/view", headers=actor, params={"key": key}).status_code == 200
    assert client.get(base + "/view", headers=owner, params={"key": qr}).status_code == 200
    assert client.get(base + "/view", headers=owner, params={"key": orphan}).status_code == 404


def test_sandbox_respects_product_audience_and_shared_limit(client):
    admin = headers(client)
    owner = buyer(client, admin)
    sku = "/api/v1/admin/commerce/products/vip_monthly"

    def change(mode):
        assert client.put(MODE, headers=admin, json={"payment_mode": mode}).is_success

    change("sandbox")
    assert client.patch(sku, headers=admin, json={"audience": "existing_user"}).is_success
    assert client.post(ORDERS, headers=owner, json=order("first")).status_code == 403
    assert client.patch(
        sku, headers=admin, json={"audience": "new_user", "purchase_limit_per_user": 1}
    ).is_success
    first = client.post(ORDERS, headers=owner, json=order("first")).json()["data"]
    assert (
        client.post(ORDERS, headers=owner, json=order("first")).json()["data"]["order_no"]
        == first["order_no"]
    )
    assert client.post(ORDERS, headers=owner, json=order("other")).status_code == 409
    change("manual")
    assert client.post(MANUAL, headers=owner, json=order("manual")).status_code == 409
    assert client.post(f"{ORDERS}/{first['order_no']}/cancel", headers=owner).is_success
    assert client.post(MANUAL, headers=owner, json=order("manual")).is_success
    change("sandbox")
    assert client.post(ORDERS, headers=owner, json=order("retry")).status_code == 409


def test_mode_create_and_cancel_require_audit(client, monkeypatch):
    admin = headers(client)
    owner = buyer(client, admin)

    def fail(method, path, actor, body):
        with monkeypatch.context() as patch:
            patch.setattr(orders, "audit", no_audit)
            with pytest.raises(RuntimeError, match="audit unavailable"):
                method(path, headers=actor, json=body)

    fail(client.put, MODE, admin, {"payment_mode": "sandbox"})
    assert client.get("/api/v1/commerce/products").json()["data"]["payment_mode"] == "manual"
    assert client.put(MODE, headers=admin, json={"payment_mode": "sandbox"}).is_success
    fail(client.post, ORDERS, owner, order("a"))
    with client.app.state.session_factory() as db:
        assert db.query(CommerceOrder).count() == 0
    row = client.post(ORDERS, headers=owner, json=order("a")).json()["data"]
    fail(client.post, f"{ORDERS}/{row['order_no']}/cancel", owner, {})
    with client.app.state.session_factory() as db:
        assert db.query(CommerceOrder).one().status == "pending"


def test_publish_uses_final_target_and_hides_recipients(client):
    admin = headers(client)
    owner = buyer(client, admin)
    outsider = buyer(client, admin, "other")
    uid = client.get("/api/v1/auth/me", headers=owner).json()["data"]["id"]
    cid = create_campaign(client, admin)["id"]
    result = client.patch(
        f"{ADMIN}/{cid}",
        headers=admin,
        json={
            "status": "published",
            "audience": "user",
            "audience_value": [uid],
            "title": "指定用户",
        },
    )
    assert result.status_code == 200
    data = result.json()["data"]
    assert data["notified_users"] == 1 and data["audience_value"] == [uid]
    with client.app.state.session_factory() as db:
        msg = db.query(Message).filter_by(kind="campaign").one()
        assert (msg.user_id, msg.title, msg.dedupe_key) == (
            uid,
            "指定用户",
            f"campaign:{cid}:{data['version']}",
        )
    public = client.get(ROOT, headers=owner).json()["data"][0]
    assert not public.get("audience_value") and "budget_cents" not in public
    event = f"{ROOT}/{cid}/event"
    assert client.post(event, headers=outsider, json={"kind": "click"}).status_code == 403
    assert client.post(event, headers=owner, json={"kind": "click"}).status_code == 200


def test_invalid_patch_does_not_publish_or_notify(client):
    admin = headers(client)
    buyer(client, admin)
    cid = create_campaign(client, admin)["id"]
    path = f"{ADMIN}/{cid}"
    assert (
        client.patch(
            path,
            headers=admin,
            json={"status": "published", "audience": "user", "audience_value": []},
        ).status_code
        == 400
    )
    with client.app.state.session_factory() as db:
        assert db.get(MarketingCampaign, cid).status == "draft"
        assert db.query(Message).filter_by(kind="campaign").count() == 0


def test_review_uses_original_reward_and_records_audit(client):
    admin = headers(client)
    owner = buyer(client, admin)
    cid = create_campaign(client, admin, auto_approve=False)["id"]
    publish(client, admin, cid)
    claim = client.post(
        f"{ROOT}/{cid}/claim", headers=owner, json={"idempotency_key": "review-snapshot"}
    ).json()["data"]
    assert client.patch(
        f"{ADMIN}/{cid}", headers=admin, json={"reward_value": {"units": 999}}
    ).is_success
    path = f"/api/v1/admin/marketing/claims/{claim['claim_no']}/review"
    out = client.post(path, headers=admin, json={"decision": "approve"}).json()["data"]
    assert out["reward_snapshot"]["token_units"] == 100
    assert client.post(path, headers=admin, json={"decision": "reject"}).status_code == 409
    with client.app.state.session_factory() as db:
        actions = list(db.scalars(select(Audit.action).order_by(Audit.id)))
        assert [a for a in actions if "marketing." in a] == [
            "admin.marketing.create",
            "admin.marketing.status",
            "marketing.claim",
            "admin.marketing.update",
            "admin.marketing.claim_review",
        ]


def test_campaign_audit_failure_rolls_back_messages_and_grants(client, monkeypatch):
    admin = headers(client)
    owner = buyer(client, admin)
    cid = create_campaign(client, admin)["id"]
    with monkeypatch.context() as patch:
        patch.setattr(campaigns, "audit", no_audit)
        with pytest.raises(RuntimeError, match="audit unavailable"):
            publish(client, admin, cid)
    with client.app.state.session_factory() as db:
        assert db.get(MarketingCampaign, cid).status == "draft"
        assert db.query(Message).filter_by(kind="campaign").count() == 0
    publish(client, admin, cid)
    with monkeypatch.context() as patch:
        patch.setattr(campaigns, "audit", no_audit)
        with pytest.raises(RuntimeError, match="audit unavailable"):
            client.post(
                f"{ROOT}/{cid}/claim", headers=owner, json={"idempotency_key": "claim-no-audit"}
            )
    with client.app.state.session_factory() as db:
        assert db.query(MarketingClaim).count() == 0


def test_last_campaign_slot_is_atomic(client):
    admin = headers(client)
    actors = [buyer(client, admin, name) for name in ("one", "two")]
    cid = create_campaign(client, admin, total_quota=1, budget_cents=100)["id"]
    publish(client, admin, cid)
    gate = Barrier(2)

    def send(actor):
        gate.wait(timeout=10)
        return client.post(
            f"{ROOT}/{cid}/claim", headers=actor, json={"idempotency_key": "last-slot"}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(send, actors)) == [200, 409]
    with client.app.state.session_factory() as db:
        assert db.query(MarketingClaim).count() == 1


def test_targeted_campaign_does_not_publish_ids_or_accept_unrelated_events(client):
    admin = headers(client)
    owner = buyer(client, admin)
    other = buyer(client, admin, "outsider")
    uid = client.get("/api/v1/auth/me", headers=owner).json()["data"]["id"]
    cid = create_campaign(client, admin, audience="user", audience_value=[uid, uid + 200])["id"]
    publish(client, admin, cid)
    row = client.get(ROOT, headers=owner).json()["data"][0]
    event = client.post(f"{ROOT}/{cid}/event", headers=other, json={"kind": "click"})
    assert (row.get("audience_value", []), event.status_code) == ([], 403)
    assert "budget_cents" not in row and "unit_cost_cents" in row


def test_manual_reward_approval_is_single_and_does_not_credit_other_rewards(client):
    from app.models.ai import AIWalletBucket
    from app.tests.test_refund_integrity import race

    admin = headers(client)
    owner = buyer(client, admin)
    cid = create_campaign(client, admin, reward_type="manual", reward_value={})["id"]
    publish(client, admin, cid)
    row = client.post(
        f"{ROOT}/{cid}/claim", headers=owner, json={"idempotency_key": "manual-grant"}
    ).json()["data"]
    assert row["status"] == "pending"
    path = f"/api/v1/admin/marketing/claims/{row['claim_no']}/review"
    with client.app.state.session_factory() as db:
        count = db.query(AIWalletBucket).count()
    responses = race(
        lambda: client.post(path, headers=admin, json={"decision": "approve", "note": "人工已核对"})
    )
    assert sorted(x.status_code for x in responses) == [200, 409]
    with client.app.state.session_factory() as db:
        assert db.query(AIWalletBucket).count() == count
        assert db.query(MarketingClaim).one().status == "granted"
        assert db.query(Audit).filter_by(action="admin.marketing.claim_review").count() == 1


def test_campaign_rejects_bad_time_or_reward_before_publication(client):
    admin = headers(client)
    cid = create_campaign(client, admin)["id"]
    path = f"{ADMIN}/{cid}"
    assert client.patch(path, headers=admin, json={"starts_at": "2030-03-02T00:00:00Z"}).is_success
    assert (
        client.patch(path, headers=admin, json={"ends_at": "2030-03-01T00:00:00Z"}).status_code
        == 400
    )
    for fields in [
        {"reward_value": {"units": "invalid"}},
        {"audience": "user", "audience_value": ["bad"]},
        {"config": {"new_user_days": "bad"}},
        {"config": {"condition": "invalid"}},
    ]:
        assert client.patch(path, headers=admin, json=fields).status_code == 400


def test_support_history_cannot_link_a_reused_attachment_id(client):
    from app.models import SupportMessage, SupportTicket

    admin = headers(client)
    actor = buyer(client, admin)
    peer = buyer(client, admin, "peer")
    base = "/api/v1/attachments"
    # Historical imports and old SQLite databases can still have retired attachment IDs.
    ticket = client.post(
        "/api/v1/support/tickets",
        headers=actor,
        json={"category": "payment", "subject": "历史凭证", "description": "核验旧工单的附件关联"},
    ).json()["data"]
    url = "/api/v1/support/tickets/" + ticket["ticket_no"]
    key = upload(client, base + "/image", peer, "proof").json()["data"]["key"]
    same_author = upload(client, base + "/image", admin, "proof").json()["data"]["key"]
    with client.app.state.session_factory.begin() as db:
        row = db.query(SupportTicket).filter_by(ticket_no=ticket["ticket_no"]).one()
        images = db.scalars(
            select(Attachment).where(Attachment.object_key.in_([key, same_author]))
        ).all()
        ids = [a.id for a in images]
        row.attachment_ids = ids
        db.add(
            SupportMessage(
                ticket_id=row.id,
                author_id=next(x.uploader_id for x in images if x.object_key == same_author),
                body="旧回复",
                attachment_ids=ids,
                created_at=row.created_at - timedelta(days=1),
            )
        )
    view = client.get(url, headers=actor).json()["data"]
    codes = [
        client.get(base + "/view", headers=actor, params={"key": k}).status_code
        for k in (key, same_author)
    ]
    assert (len(view["attachments"]), len(view["messages"][-1]["attachments"]), codes) == (
        0,
        0,
        [404, 404],
    )
    assert client.get(base + "/view", headers=peer, params={"key": key}).is_success


def test_same_product_slot_is_serialized_across_order_modes(client):
    from app.tests.test_refund_integrity import race

    admin = headers(client)
    actor = buyer(client, admin)
    assert client.patch(
        "/api/v1/admin/commerce/products/vip_monthly",
        headers=admin,
        json={"purchase_limit_per_user": 1},
    ).is_success
    assert client.put(MODE, headers=admin, json={"payment_mode": "sandbox"}).is_success
    keys = iter(("one", "two"))
    responses = race(lambda: client.post(ORDERS, headers=actor, json=order(next(keys))))
    assert sorted(x.status_code for x in responses) == [200, 409]
    assert client.put(MODE, headers=admin, json={"payment_mode": "manual"}).is_success
    assert client.post(MANUAL, headers=actor, json=order("manual")).status_code == 409


def coupon_path(client, admin, owner):
    cid = create_campaign(
        client, admin, reward_type="coupon", reward_value={"kind": "membership_days", "days": 3}
    )["id"]
    publish(client, admin, cid)
    row = client.post(
        f"{ROOT}/{cid}/claim", headers=owner, json={"idempotency_key": "coupon-race"}
    ).json()["data"]["coupon"]
    return (
        f"/api/v1/marketing/coupons/{row['code']}/redeem",
        f"/api/v1/admin/marketing/coupons/{row['id']}/revoke",
    )


def test_coupon_cannot_be_redeemed_twice_in_parallel(client):
    from app.tests.test_refund_integrity import race

    admin = headers(client)
    owner = buyer(client, admin)
    path, _ = coupon_path(client, admin, owner)
    responses = race(lambda: client.post(path, headers=owner))
    assert sorted(x.status_code for x in responses) == [200, 409]


def test_coupon_audit_failure_preserves_active_coupon(client, monkeypatch):
    from app.models import MarketingCoupon

    admin = headers(client)
    owner = buyer(client, admin)
    redeem, revoke = coupon_path(client, admin, owner)
    monkeypatch.setattr(campaigns, "audit", no_audit)
    for path, actor in ((revoke, admin), (redeem, owner)):
        with pytest.raises(RuntimeError, match="audit unavailable"):
            client.post(path, headers=actor)
        with client.app.state.session_factory() as db:
            assert db.query(MarketingCoupon).one().status == "active"


def test_duplicate_click_is_idempotent_in_parallel(client):
    from app.models import MarketingEvent
    from app.tests.test_refund_integrity import race

    admin = headers(client)
    owner = buyer(client, admin)
    cid = create_campaign(client, admin)["id"]
    publish(client, admin, cid)
    responses = race(
        lambda: client.post(f"{ROOT}/{cid}/event", headers=owner, json={"kind": "click"})
    )
    assert [x.status_code for x in responses] == [200, 200]
    with client.app.state.session_factory() as db:
        assert db.query(MarketingEvent).filter_by(kind="click").count() == 1


def expired_order(client, admin, owner, mode):
    from app.models import MarketingCoupon
    from app.tests.test_order_coupons import discount_coupon

    code = discount_coupon(client, admin, owner, "discount_timeout")
    assert client.put(MODE, headers=admin, json={"payment_mode": mode}).is_success

    def create(key):
        return client.post(
            MANUAL if mode == "manual" else ORDERS,
            headers=owner,
            json={**order(key), "coupon_code": code},
        ).json()["data"]["order_no"]

    first = create("expired")
    with client.app.state.session_factory.begin() as db:
        row = db.query(MarketingCoupon).filter_by(code=code).one()
        row.locked_until = utcnow() - timedelta(minutes=1)
    return first, create


def test_expired_order_cannot_start_or_simulate_payment(client):
    from app.models import CommercePayment

    admin = headers(client)
    owner = buyer(client, admin)
    first, _ = expired_order(client, admin, owner, "sandbox")
    path = f"{ORDERS}/{first}"
    start = client.post(path + "/pay", headers=owner, json={"provider": "sandbox"})
    pay = client.post(path + "/sandbox-pay", headers=owner)
    assert (start.status_code, pay.status_code) == (409, 409)
    with client.app.state.session_factory() as db:
        assert db.query(CommercePayment).count() == 0


def test_late_payment_keeps_evidence_without_using_new_orders_coupon(client):
    from app.errors import ApiError
    from app.models import CommerceLedger, CommercePayment, MarketingCoupon
    from app.modules.commerce.services.commerce import mark_paid

    admin = headers(client)
    owner = buyer(client, admin)
    first, create = expired_order(client, admin, owner, "sandbox")
    second = create("next")
    factory = client.app.state.session_factory
    for _ in range(2):
        with factory() as db:
            first_order = db.query(CommerceOrder).filter_by(order_no=first).one()
            with pytest.raises(ApiError) as error:
                mark_paid(
                    db,
                    client.app.state.settings,
                    provider="sandbox",
                    order_no=first,
                    provider_trade_no="late-payment",
                    event_id="late-callback",
                    amount_cents=first_order.amount_cents,
                    currency="CNY",
                    payload={},
                )
            assert error.value.status == 409
    with factory() as db:
        assert db.query(CommercePayment).one().status == "paid"
        assert db.query(CommerceOrder).filter_by(order_no=first).one().fulfillment_status == "none"
        assert db.query(CommerceLedger).count() == 0
        assert db.query(MarketingCoupon).one().locked_ref == second
    assert client.post(f"{ORDERS}/{second}/sandbox-pay", headers=owner).is_success


def test_old_manual_order_cannot_consume_reassigned_discount(client):
    from app.models import CommerceManualLedger, MarketingCoupon

    admin = headers(client)
    owner = buyer(client, admin)
    first, create = expired_order(client, admin, owner, "manual")
    second = create("next")

    def transition(number, action):
        return client.post(
            f"/api/v1/admin/commerce/manual-orders/{number}/transition",
            headers=admin,
            json={"action": action, "note": "合成核验"},
        )

    assert transition(first, "confirm").is_success
    assert transition(first, "fulfill").status_code == 409
    with client.app.state.session_factory() as db:
        assert db.query(CommerceManualLedger).count() == 0
        assert db.query(MarketingCoupon).one().locked_ref == second
    assert transition(second, "confirm").is_success
    assert transition(second, "fulfill").is_success
    with client.app.state.session_factory() as db:
        assert db.query(CommerceManualLedger).count() == 2
        assert db.query(MarketingCoupon).one().status == "used"
