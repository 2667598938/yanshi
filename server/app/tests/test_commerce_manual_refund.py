from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.errors import ApiError
from app.models import CommerceOrder, CommerceProduct, User
from app.models.ai import AIWalletBucket
from app.models.operations import CommerceManualLedger, CommerceManualOrder, GiftReceipt
from app.models.system import Audit
from app.services.commerce_manual_refund import record_unresolved, require_original_grant
from app.time import utcnow

INVALID_NUMBERS = {
    "online_number": "YS7",
    "missing_number": "",
    "bare_prefix": "MO",
    "oversized_source": "MO" + "1" * 24,
}
SALE_MISMATCHES = (
    "online_collision",
    "wrong_product_id",
    "missing_product_id",
    "non_integer_product_id",
    "wrong_snapshot_price",
    "missing_snapshot_price",
    "non_integer_snapshot_price",
    "wrong_snapshot_currency",
    "non_cny_order",
    "wrong_discount",
    "created_after_confirmation",
    "excessive_days",
    *INVALID_NUMBERS,
)


@pytest.mark.parametrize(
    "case",
    [
        "valid",
        *SALE_MISMATCHES,
        "expired",
        "online",
        "later_manual",
        "gift",
        "permanent",
        "no_receipt",
        "wrong_user",
        "wrong_amount",
        "no_proof",
        "wrong_currency",
        "wrong_original_reference",
        "missing_original_reference",
        "invalid_snapshot",
        "invalid_days",
        "blank_reference",
        "invalid_reference",
        "invalid_refund_reference",
        "token_bucket",
        "foreign_token_bucket",
        "unknown_channel",
        "receipt_before_confirmation",
        "credit_after_fulfillment",
        "missing_receipt_time",
        "late_receipt",
        "future_fulfillment",
        "early_cash",
        "future_cash",
        "early_membership",
        "future_membership",
        "credit_after_recorded_refund",
        "not_completed",
        "duplicate",
        "missing",
        "wrong_days",
        "previous_refund",
        "cancel_audit",
        "reject_audit",
        "close_audit",
        "gift_audit",
        "gift_receipt",
        "refund_audit",
        "unfulfilled_audit",
        "pending_audit",
        "closed_audit",
    ],
)
def test_manual_grant_requires_exact_original_proof(client, case):
    now = utcnow()
    order = SimpleNamespace(
        id=7,
        user_id=1,
        order_no="MO7",
        source="manual",
        status="fulfilled",
        amount_cents=1900,
        discount_cents=101 if case == "wrong_discount" else 100,
        currency="CNY",
        created_at=now + timedelta(seconds=1) if case == "created_after_confirmation" else now,
        confirmed_at=now,
        fulfilled_at=now,
        cancelled_at=None,
        product_snapshot={"kind": "membership", "days": 30, "price_cents": 2000, "currency": "CNY"},
    )
    buyer = SimpleNamespace(
        id=1,
        vip_permanent=case == "permanent",
        vip_until=now + timedelta(days=0 if case == "expired" else 30),
        vip_source_order_no={"online": "YS7", "later_manual": "manual:MO8", "gift": None}.get(
            case, "manual:MO7"
        ),
    )
    receipt = SimpleNamespace(
        order_id=7,
        user_id=2 if case == "wrong_user" else 1,
        confirmed_at=now,
        payment_channel="unknown" if case == "unknown_channel" else "cash",
        payment_reference="offline-7",
        amount_cents=1 if case == "wrong_amount" else 1900,
        currency="CNY",
        refund_reference="prior" if case == "previous_refund" else None,
        refunded_at=None,
        refunded_by=None,
        refund_note=None,
    )
    evidence = SimpleNamespace(
        amount_cents=1900,
        currency="USD" if case == "wrong_currency" else "CNY",
        refund_completed=case != "not_completed",
        refund_reference="return-7",
        note="已线下完成",
    )
    # Agreement between two restored fields does not turn an online number
    # or a truncated key into the original manual grant.
    if case in INVALID_NUMBERS:
        order.order_no = INVALID_NUMBERS[case]
        buyer.vip_source_order_no = "manual:" + order.order_no
    if case != "missing_original_reference":
        evidence.payment_reference = (
            "another" if case == "wrong_original_reference" else "offline-7"
        )
    if case == "invalid_snapshot":
        order.product_snapshot = ["legacy"]
    if case == "invalid_days":
        order.product_snapshot["days"] = True
    if case == "blank_reference":
        receipt.payment_reference = " "
    if case == "invalid_reference":
        receipt.payment_reference = evidence.payment_reference = "offline 7"
    if case == "invalid_refund_reference":
        evidence.refund_reference = "refund 7"
    if case == "receipt_before_confirmation":
        receipt.confirmed_at = order.confirmed_at - timedelta(seconds=1)
    if case == "credit_after_fulfillment":
        order.confirmed_at = now + timedelta(hours=1)
    if case == "missing_receipt_time":
        receipt.confirmed_at = None
    if case == "late_receipt":
        receipt.confirmed_at = now + timedelta(seconds=1)
    if case == "future_fulfillment":
        order.fulfilled_at = now + timedelta(seconds=1)
    if case == "credit_after_recorded_refund":
        buyer.vip_source_order_no = "YS8"
        receipt.refunded_at = now
        receipt.refunded_by = 4
        receipt.refund_reference = evidence.refund_reference
        receipt.refund_note = evidence.note
        now += timedelta(seconds=1)
    # Use the configured test database, including its foreign keys, on both engines.
    with client.app.state.session_factory() as db:
        db.add(User(id=4, email="actor@example.invalid", nickname="actor", password_hash="fixture"))
        product = CommerceProduct(
            sku="fixture-membership", kind="membership", title="合成会员", price_cents=1900, days=30
        )
        db.add(product)
        db.flush()
        # The frozen price includes the 100-cent discount. The current catalogue
        # price may have changed since purchase and cannot prove the original sale.
        order.product_id = product.id
        snapshot = order.product_snapshot
        if isinstance(snapshot, dict):
            snapshot["id"] = order.product_id
        if case == "wrong_product_id":
            snapshot["id"] += 1
        elif case == "missing_product_id":
            del snapshot["id"]
        elif case == "non_integer_product_id":
            snapshot["id"] = float(order.product_id)
        elif case == "wrong_snapshot_price":
            snapshot["price_cents"] += 1
        elif case == "missing_snapshot_price":
            del snapshot["price_cents"]
        elif case == "non_integer_snapshot_price":
            snapshot["price_cents"] = 2000.0
        elif case == "wrong_snapshot_currency":
            snapshot["currency"] = "USD"
        elif case == "non_cny_order":
            order.currency = receipt.currency = evidence.currency = snapshot["currency"] = "USD"
        elif case == "excessive_days":
            snapshot["days"] = 1_000_000_000
        db.add(CommerceManualOrder(**vars(order)))
        db.flush()
        if case in {"online_collision", "valid", "expired"}:
            db.add(
                CommerceOrder(
                    order_no="MO7" if case == "online_collision" else "YS7",
                    user_id=order.user_id,
                    product_id=order.product_id,
                    product_snapshot=snapshot,
                    amount_cents=order.amount_cents,
                    discount_cents=order.discount_cents,
                )
            )
        if case in {"token_bucket", "foreign_token_bucket", "valid"}:
            db.add(
                AIWalletBucket(
                    user_id=4 if case == "foreign_token_bucket" else 1,
                    grant_key="manual:MO70" if case == "valid" else "manual:MO7",
                    available=1,
                )
            )
        if case in {"gift_receipt", "valid", "expired"}:
            number = "MO7" if case == "gift_receipt" else "MO70"
            db.add(GiftReceipt(request_id="gift", fingerprint="fixture", order_no=number))
        history = {
            "cancel_audit": ("commerce.manual.cancel", "MO7"),
            "reject_audit": ("admin.commerce.manual.reject", "MO7"),
            "close_audit": ("admin.commerce.manual.close", "MO7"),
            "gift_audit": ("admin.commerce.manual.gift", "MO7"),
            "refund_audit": ("admin.commerce.manual.refund", "MO7"),
            "unfulfilled_audit": ("admin.commerce.manual.unfulfilled_refund", "MO7"),
            "pending_audit": ("commerce.manual.membership_pending", "MO7"),
            "closed_audit": ("commerce.manual.membership_closed.MO7", "{}"),
        }
        if case in history:
            action, detail = history[case]
            db.add(Audit(action=action, detail=detail, actor_id=4, user_id=1))
        elif case == "valid":
            db.add(Audit(action="commerce.manual.cancel", detail="MO70"))
            db.add(Audit(action="admin.commerce.manual.reject", detail="MO70"))
            db.add(Audit(action="admin.commerce.manual.close", detail="MO70"))
            db.add(Audit(action="admin.commerce.manual.gift", detail="MO70"))
            db.add(Audit(action="admin.commerce.manual.fulfill", detail="MO7"))
            db.add(Audit(action="admin.commerce.manual.refund", detail="MO70"))
            db.add(Audit(action="commerce.manual.membership_closed.MO70", detail="{}"))
        accounts = ["membership"]
        if case != "missing":
            accounts.append("cash")
        if case == "duplicate":
            accounts.append("membership")
        days = {"wrong_days": 29, "excessive_days": 1_000_000_000}.get(case, 30)
        for account in accounts:
            credited_at = now
            if case == f"early_{account}":
                credited_at -= timedelta(seconds=1)
            elif case == f"future_{account}":
                credited_at += timedelta(seconds=1)
            db.add(
                CommerceManualLedger(
                    order_id=7,
                    created_at=credited_at,
                    account=account,
                    direction="credit",
                    amount_cents=1900,
                    units=days if account == "membership" else 0,
                )
            )
        db.flush()
        args = (
            db,
            order,
            buyer,
            None if case == "no_receipt" else receipt,
            None if case == "no_proof" else evidence,
            now,
        )
        before = (vars(order).copy(), vars(buyer).copy(), vars(receipt).copy())
        if case == "valid":
            assert require_original_grant(*args) == 30
        else:
            with pytest.raises(ApiError) as exc:
                require_original_grant(*args)
            assert exc.value.status == 409
            assert "人工对账" in exc.value.message and "勿再次转账" in exc.value.message

        assert (vars(order), vars(buyer), vars(receipt)) == before
        assert not db.new and not db.dirty and not db.deleted

        # An unproven sale must not become eligible for registration just
        # because a later purchase has replaced the original grant.
        if (
            case in SALE_MISMATCHES
            or case in history
            or case
            in {
                "token_bucket",
                "foreign_token_bucket",
                "gift_receipt",
                "invalid_refund_reference",
            }
        ):
            buyer.vip_source_order_no = "YS8"
        original_order = vars(order).copy()
        original_buyer = vars(buyer).copy()
        original_receipt = vars(receipt).copy()
        if case in {"expired", "online", "later_manual", "gift", "permanent"}:
            assert record_unresolved(*args, actor_id=4) is True
            assert receipt.refund_reference == "return-7"
            assert receipt.refunded_at == now and receipt.refunded_by == 4
            # A second submission, a different operator and a changed voucher
            # must never replace the original proof.
            saved = vars(receipt).copy()
            assert record_unresolved(*args, actor_id=4) is False
            with pytest.raises(ApiError) as other:
                record_unresolved(*args, actor_id=5)
            assert other.value.status == 409
            receipt.refunded_at = order.fulfilled_at - timedelta(seconds=1)
            with pytest.raises(ApiError) as premature:
                record_unresolved(*args, actor_id=4)
            assert premature.value.status == 409
            assert receipt.refunded_at == order.fulfilled_at - timedelta(seconds=1)
            receipt.refunded_at = now + timedelta(seconds=1)
            with pytest.raises(ApiError) as future:
                record_unresolved(*args, actor_id=4)
            assert future.value.status == 409
            assert receipt.refunded_at == now + timedelta(seconds=1)
            receipt.refunded_at = now
            evidence.refund_reference = "another"
            with pytest.raises(ApiError) as changed:
                record_unresolved(*args, actor_id=4)
            assert changed.value.status == 409 and vars(receipt) == saved
        else:
            with pytest.raises(ApiError) as rejected:
                record_unresolved(*args, actor_id=4)
            assert rejected.value.status == 409 and vars(receipt) == original_receipt
            assert "人工对账" in rejected.value.message and "勿再次转账" in rejected.value.message
        assert vars(order) == original_order and vars(buyer) == original_buyer
        assert not db.new and not db.dirty and not db.deleted
