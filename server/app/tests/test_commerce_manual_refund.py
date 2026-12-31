from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.errors import ApiError
from app.models.operations import CommerceManualLedger
from app.services.commerce_manual_refund import require_original_grant
from app.time import utcnow


@pytest.mark.parametrize(
    "case",
    [
        "valid",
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
        "not_completed",
        "duplicate",
        "missing",
        "wrong_days",
        "previous_refund",
    ],
)
def test_manual_grant_requires_exact_original_proof(case):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    now = utcnow()
    order = SimpleNamespace(
        id=7,
        user_id=1,
        order_no="MO7",
        source="manual",
        status="fulfilled",
        amount_cents=1900,
        currency="CNY",
        confirmed_at=now,
        fulfilled_at=now,
        cancelled_at=None,
        product_snapshot={"kind": "membership", "days": 30},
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
    engine = create_engine("sqlite://")
    CommerceManualLedger.__table__.create(engine)
    with Session(engine) as db:
        accounts = ["membership"]
        if case != "missing":
            accounts.append("cash")
        if case == "duplicate":
            accounts.append("membership")
        for account in accounts:
            db.add(
                CommerceManualLedger(
                    order_id=7,
                    account=account,
                    direction="credit",
                    amount_cents=1900,
                    units=(29 if case == "wrong_days" else 30) if account == "membership" else 0,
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
        if case == "valid":
            assert require_original_grant(*args) == 30
        else:
            with pytest.raises(ApiError) as exc:
                require_original_grant(*args)
            assert exc.value.status == 409
        assert not db.new and not db.dirty and not db.deleted
