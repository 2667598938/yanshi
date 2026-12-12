"""Same buyer + command key = one committed order, one audit, one coupon lock."""

import os
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError
from app.models import Audit, MarketingCoupon, User
from app.models.operations import CommerceManualOrder
from app.services import commerce, operations
from app.tests.conftest import login
from app.tests.test_order_coupons import discount_coupon, h


def test_coupon_replay_conflicts_and_atomic_audit(client):
    auth = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    code = discount_coupon(client, auth, auth, "race_coupon")
    path = "/api/v1/commerce/manual-orders"
    body = dict(
        sku="vip_monthly", idempotency_key="manual-replay-test", note="复核", coupon_code=code
    )
    first = client.post(path, headers=auth, json=body)
    assert first.status_code == 200
    no = first.json()["data"]["order_no"]
    replay = client.post(
        path, headers=auth, json={**body, "note": " 复核 ", "coupon_code": code.lower()}
    )
    assert replay.json()["data"]["order_no"] == no
    for changed in ({"sku": "vip_quarterly"}, {"note": "其他"}, {"coupon_code": ""}):
        assert client.post(path, headers=auth, json={**body, **changed}).status_code == 409
    with client.app.state.session_factory() as db:
        coupon = db.scalar(select(MarketingCoupon).where(MarketingCoupon.code == code))
        assert (coupon.status, coupon.locked_ref) == ("locked", no)
        audits = db.scalars(select(Audit).where(Audit.action == "commerce.manual.create")).all()
        assert (
            len(audits) == 1 and audits[0].detail == no and audits[0].actor_id == audits[0].user_id
        )

    another = discount_coupon(client, auth, auth, "rollback_coupon")

    def fail_audit(_mapper, _conn, obj):
        if obj.action == "commerce.manual.create":
            raise RuntimeError("synthetic audit write failure")

    event.listen(Audit, "before_insert", fail_audit)
    try:
        with pytest.raises(RuntimeError, match="synthetic audit"):
            client.post(
                path,
                headers=auth,
                json={**body, "idempotency_key": "rollback-replay", "coupon_code": another},
            )
    finally:
        event.remove(Audit, "before_insert", fail_audit)
    with client.app.state.session_factory() as db:
        assert (
            db.scalar(
                select(CommerceManualOrder.id).where(
                    CommerceManualOrder.idempotency_key == "rollback-replay"
                )
            )
            is None
        )
        coupon = db.scalar(select(MarketingCoupon).where(MarketingCoupon.code == another))
        assert coupon.status == "active" and coupon.locked_ref is None


def _start_worker(barrier):
    global _worker_barrier
    _worker_barrier = barrier


def _compete(url, buyer, key, sku):
    engine = create_engine(url)
    try:
        with Session(engine) as db:
            user = db.get(User, buyer)
            pid = (
                db.scalar(text("SELECT pg_backend_pid()"))
                if engine.dialect.name == "postgresql"
                else None
            )
            _worker_barrier.wait(timeout=30)
            try:
                row = operations.create_manual_order(
                    db, Settings(environment="test"), user, sku, key
                )
                result = ("ok", row.order_no)
            except ApiError as exc:
                result = ("rejected", exc.status)
            return os.getpid(), pid, result
    finally:
        engine.dispose()


@pytest.mark.parametrize("backend", ["sqlite", "postgresql"])
def test_two_processes_receive_stable_receipt(client, backend):
    # PostgreSQL is opt-in and must already be at the tested revision in a fresh,
    # isolated, expressly named DB; no production endpoint is accepted.
    url = client.app.state.settings.database_url
    if backend == "postgresql":
        url = os.getenv("YANSHI_TEST_MANUAL_IDEMPOTENCY_URL")
        if not url:
            pytest.skip("requires isolated PostgreSQL manual-order test database")
        target = make_url(url)
        assert (
            target.drivername == "postgresql+psycopg"
            and target.database == "yanshi_manual_idem_synthetic"
        )
        assert target.host == "127.0.0.1" or (
            target.host is None and target.query.get("host", "").startswith("/tmp/")
        )
    engine = create_engine(url)
    try:
        with Session(engine) as db:
            u = User(
                email=f"{uuid4().hex}@test.invalid", nickname="合成夹具", password_hash="unused"
            )
            db.add(u)
            commerce.seed_products(db, Settings(environment="test"))
            db.commit()
            uid = u.id
        ctx = get_context("spawn")
        with ProcessPoolExecutor(
            2, mp_context=ctx, initializer=_start_worker, initargs=(ctx.Barrier(2),)
        ) as pool:
            for skus in (("vip_monthly", "vip_monthly"), ("vip_monthly", "vip_quarterly")):
                key = uuid4().hex
                futures = [pool.submit(_compete, url, uid, key, sku) for sku in skus]
                items = [f.result(timeout=45) for f in futures]
                assert len({item[0] for item in items}) == 2
                if backend == "postgresql":
                    assert len({item[1] for item in items}) == 2
                results = [x[2] for x in items]
                with Session(engine) as db:
                    order = db.scalars(
                        select(CommerceManualOrder).where(
                            CommerceManualOrder.user_id == uid,
                            CommerceManualOrder.idempotency_key == key,
                        )
                    ).one()
                    assert (
                        db.scalar(
                            select(func.count())
                            .select_from(Audit)
                            .where(
                                Audit.action == "commerce.manual.create",
                                Audit.detail == order.order_no,
                            )
                        )
                        == 1
                    )
                    if skus[0] == skus[1]:
                        assert results == [("ok", order.order_no)] * 2
                    else:
                        assert set(results) == {("ok", order.order_no), ("rejected", 409)}
    finally:
        engine.dispose()
