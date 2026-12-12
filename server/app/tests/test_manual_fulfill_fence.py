from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError
from test_operations import h, login, member, setup_contact

from app.models import Audit, User
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.services import operations


def test_competing_manual_fulfillments_commit_one_grant_and_preserve_reviewer_note(client):
    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    mh = h(member(client, ah, email="synthetic-manual@example.test")["access_token"])
    setup_contact(client, ah)
    order = client.post(
        "/api/v1/commerce/manual-orders",
        headers=mh,
        json={"sku": "vip_monthly", "idempotency_key": "synthetic-fulfill-fence"},
    ).json()["data"]
    no = order["order_no"]
    url = f"/api/v1/admin/commerce/manual-orders/{no}/transition"

    def action(headers, kind, note):
        return client.post(url, headers=headers, json={"action": kind, "note": note})

    assert action(mh, "fulfill", "denied").status_code == 403
    assert action(ah, "fulfill", "unconfirmed").status_code == 409
    assert action(ah, "confirm", "verified").status_code == 200
    assert action(ah, "confirm", "second-confirm").status_code == 409
    sessions = client.app.state.session_factory

    # Synthetic failure at the cash posting boundary; the successful transition
    # must commit the entitlement and both ledger entries together, or none.
    def reject_cash(mapper, conn, row):
        if row.account == "cash":
            raise IntegrityError("synthetic posting unavailable", {}, RuntimeError())

    event.listen(CommerceManualLedger, "before_insert", reject_cash)
    try:
        with sessions() as db:
            actor = db.scalar(select(User).where(User.email == "admin@test.com"))
            with pytest.raises(IntegrityError):
                operations.admin_transition(db, actor, no, "fulfill", "not-committed")
            db.rollback()
    finally:
        event.remove(CommerceManualLedger, "before_insert", reject_cash)
    with sessions() as db:
        unchanged = db.scalar(select(CommerceManualOrder).where(CommerceManualOrder.order_no == no))
        assert unchanged.status == "confirmed" and unchanged.review_note == "verified"
        assert unchanged.fulfilled_at is None and db.get(User, unchanged.user_id).vip_until is None
        assert not db.scalars(
            select(CommerceManualLedger).where(CommerceManualLedger.order_id == unchanged.id)
        ).all()
    with sessions() as stale:
        actor = stale.scalar(select(User).where(User.email == "admin@test.com"))
        snapshot = stale.scalar(
            select(CommerceManualOrder).where(CommerceManualOrder.order_no == no)
        )
        assert snapshot.status == "confirmed"
        gate = Barrier(2)

        def worker(note):
            with sessions() as db:
                reviewer = db.scalar(select(User).where(User.email == "admin@test.com"))
                gate.wait(timeout=10)
                return operations.admin_transition(db, reviewer, no, "fulfill", note).status

        with ThreadPoolExecutor(2) as pool:
            statuses = list(pool.map(worker, ["winner-1", "winner-2"]))
        assert statuses == ["fulfilled", "fulfilled"]
        # Separate service transaction had already loaded the old confirmed order.
        operations.admin_transition(stale, actor, no, "fulfill", "stale-retry")
    with sessions() as db:
        saved = db.scalar(select(CommerceManualOrder).where(CommerceManualOrder.order_no == no))
        rows = db.scalars(
            select(CommerceManualLedger).where(CommerceManualLedger.order_id == saved.id)
        ).all()
        assert sorted((r.account, r.direction, r.units) for r in rows) == [
            ("cash", "credit", 0),
            ("membership", "credit", saved.product_snapshot["days"]),
        ]
        assert saved.review_note in {"winner-1", "winner-2"}
        assert (
            db.query(Audit).filter_by(action="admin.commerce.manual.fulfill", detail=no).count()
            == 1
        )
        assert (
            db.query(Audit).filter_by(action="admin.commerce.manual.confirm", detail=no).count()
            == 1
        )
        assert saved.status == "fulfilled"
        until = db.get(User, saved.user_id).vip_until
        assert (
            abs(
                (until - saved.fulfilled_at).total_seconds()
                - saved.product_snapshot["days"] * 86400
            )
            < 3
        )
