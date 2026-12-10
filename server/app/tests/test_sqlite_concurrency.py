"""SQLite 写事务串行化与营销/人工订单并发竞态回归测试。

用文件库 + 多 session/线程模拟并发请求（每线程独立连接，DB 级写锁
真实生效）。修复前：活动名额 1 可被 8 人同时领走、预算超支、同一
优惠券可多次兑换、人工订单突破限购、同幂等键并发裸 IntegrityError。
"""

import sqlite3
import threading
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError

from app.database import Base, begin_write_transaction, make_database, run_with_locked_retry
from app.errors import ApiError
from app.models import (
    CommerceProduct,
    MarketingCampaign,
    MarketingClaim,
    MarketingCoupon,
    User,
)
from app.models.ai import AIWalletBucket
from app.models.operations import CommerceManualOrder
from app.services import marketing, operations
from app.services.sync import execute_commands

SETTINGS = SimpleNamespace(commerce_payment_mode="manual")


@pytest.fixture
def sessions(tmp_path):
    engine, factory = make_database(f"sqlite:///{tmp_path}/concurrency.db")
    Base.metadata.create_all(engine)
    with factory() as db:
        for i in range(1, 9):
            db.add(User(id=i, email=f"u{i}@test.com", nickname=f"u{i}", password_hash="x"))
        db.commit()
    yield factory
    engine.dispose()


def run_concurrent(factory, fn, n=8):
    """n 个线程同时执行 fn(db, i)，每线程独立 session 且先做鉴权式读。"""
    barrier = threading.Barrier(n)
    results = []

    def worker(i):
        with factory() as db:
            db.get(User, (i % 8) + 1)  # 模拟 get_current_user 的前置读
            barrier.wait()
            try:
                results.append(("ok", fn(db, i)))
            except ApiError as exc:
                results.append(("api", exc.status, exc.code))
            except Exception as exc:  # noqa: BLE001 - 汇总后统一断言无裸异常
                results.append(("EXC", type(exc).__name__, str(exc)[:200]))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not [r for r in results if r[0] == "EXC"], results
    return results


def add_campaign(factory, **overrides):
    values = {
        "id": 1,
        "code": "c1",
        "title": "活动",
        "status": "published",
        "audience": "all",
        "total_quota": 1,
        "per_user_limit": 1,
        "budget_cents": 100,
        "unit_cost_cents": 100,
        "reward_type": "membership_days",
        "reward_value": {"days": 1},
        "auto_approve": True,
        "created_by": 1,
    }
    values.update(overrides)
    with factory() as db:
        db.add(MarketingCampaign(**values))
        db.commit()


# ---------------------------------------------------------------- 写事务助手
def test_begin_write_after_auth_read_holds_lock_and_expires_stale(sessions):
    db = sessions()
    user = db.get(User, 1)
    assert user.nickname == "u1"
    with sessions() as other:
        other.execute(update(User).where(User.id == 1).values(nickname="fresh"))
        other.commit()
    assert begin_write_transaction(db) is True
    # 加锁前缓存的旧快照被失效，锁内重读到最新值
    assert user.nickname == "fresh"
    assert begin_write_transaction(db) is True  # 幂等，不重复 BEGIN
    # 另一个连接此时拿不到写锁
    contender = sessions()
    contender.connection().exec_driver_sql("PRAGMA busy_timeout=200")
    with pytest.raises(OperationalError):
        begin_write_transaction(contender)
    contender.rollback()
    contender.close()
    db.rollback()
    db.close()


def test_begin_write_upgrades_readonly_deferred_transaction(sessions):
    db = sessions()
    db.connection().exec_driver_sql("BEGIN")  # deferred 只读事务
    assert db.get(User, 1).nickname == "u1"
    assert begin_write_transaction(db) is True
    assert db.connection().connection.driver_connection.in_transaction
    db.rollback()
    db.close()


def test_begin_write_does_not_discard_already_written_transaction(sessions):
    db = sessions()
    db.execute(update(User).where(User.id == 1).values(nickname="written"))
    # 已写入的事务无法升级，原样返回且不丢弃写入
    assert begin_write_transaction(db) is False
    db.commit()
    db.close()
    with sessions() as check:
        assert check.get(User, 1).nickname == "written"


def test_pooled_connection_does_not_keep_immediate_flag(sessions):
    db = sessions()
    assert begin_write_transaction(db) is True
    db.close()  # 未提交直接关闭，连接回池
    reused = sessions()
    assert begin_write_transaction(reused) is True
    assert reused.connection().connection.driver_connection.in_transaction
    reused.rollback()
    reused.close()


def test_locked_retry_recovers_and_exhausts_to_503(sessions):
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise OperationalError(
                "BEGIN IMMEDIATE", {}, sqlite3.OperationalError("database is locked")
            )
        return "done"

    with sessions() as db:
        assert run_with_locked_retry(db, flaky) == "done"

    holder = sessions()
    begin_write_transaction(holder)
    contender = sessions()
    contender.connection().exec_driver_sql("PRAGMA busy_timeout=100")
    with pytest.raises(ApiError) as excinfo:
        run_with_locked_retry(contender, lambda: begin_write_transaction(contender))
    assert excinfo.value.status == 503
    assert excinfo.value.code == 50301
    contender.close()
    holder.rollback()
    holder.close()


def test_locked_error_handler_returns_503_not_500():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.errors import install_errors

    app = FastAPI()
    install_errors(app)

    @app.get("/locked")
    def locked():
        raise OperationalError(
            "BEGIN IMMEDIATE", {}, sqlite3.OperationalError("database is locked")
        )

    @app.get("/other")
    def other():
        raise OperationalError("SELECT", {}, sqlite3.OperationalError("no such table: x"))

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/locked")
    assert resp.status_code == 503
    assert resp.json()["code"] == 50301
    assert resp.headers["retry-after"] == "1"
    assert client.get("/other").status_code == 500


# ---------------------------------------------------------------- 活动领取
def test_claim_concurrent_respects_quota_and_budget(sessions):
    add_campaign(sessions)
    results = run_concurrent(
        sessions,
        lambda db, i: marketing.claim_campaign(db, db.get(User, i + 1), 1, f"k{i}")["claim_no"],
    )
    assert len([r for r in results if r[0] == "ok"]) == 1
    assert all(r[1:] == (409, 40903) for r in results if r[0] == "api")
    with sessions() as db:
        assert db.scalar(select(func.count(MarketingClaim.id))) == 1
        assert db.scalar(select(func.sum(MarketingClaim.cost_cents))) == 100


def test_claim_concurrent_same_user_respects_per_user_limit(sessions):
    add_campaign(sessions, total_quota=0, budget_cents=0, unit_cost_cents=0)
    results = run_concurrent(
        sessions,
        lambda db, i: marketing.claim_campaign(db, db.get(User, 1), 1, f"k{i}")["claim_no"],
    )
    assert len([r for r in results if r[0] == "ok"]) == 1
    assert all(r[1:] == (409, 40902) for r in results if r[0] == "api")


def test_claim_concurrent_same_idempotency_key_returns_same_claim(sessions):
    add_campaign(sessions, total_quota=0, budget_cents=0, unit_cost_cents=0)
    results = run_concurrent(
        sessions,
        lambda db, i: marketing.claim_campaign(db, db.get(User, 1), 1, "same")["claim_no"],
    )
    assert all(r[0] == "ok" for r in results)
    assert len({r[1] for r in results}) == 1
    with sessions() as db:
        assert db.scalar(select(func.count(MarketingClaim.id))) == 1


def test_record_event_concurrent_same_event_is_idempotent(sessions):
    add_campaign(sessions)
    results = run_concurrent(
        sessions,
        lambda db, i: marketing.record_event(db, db.get(User, 1), 1, "click", "2026-12-09")[
            "kind"
        ],
    )
    assert all(r[0] == "ok" for r in results), results


# ---------------------------------------------------------------- 优惠券兑换
def test_redeem_concurrent_grants_membership_once(sessions):
    with sessions() as db:
        db.add(
            MarketingCoupon(
                id=1,
                user_id=1,
                code="CPN1",
                kind="membership_days",
                value={"days": 10},
                status="active",
            )
        )
        db.commit()
    results = run_concurrent(
        sessions, lambda db, i: marketing.redeem_coupon(db, db.get(User, 1), "CPN1")["status"]
    )
    assert len([r for r in results if r[0] == "ok"]) == 1
    assert all(r[1:] == (409, 40901) for r in results if r[0] == "api")
    with sessions() as db:
        assert db.get(MarketingCoupon, 1).status == "used"


def test_redeem_concurrent_grants_token_once(sessions):
    with sessions() as db:
        db.add(
            MarketingCoupon(
                id=1,
                user_id=1,
                code="CPN2",
                kind="token_units",
                value={"units": 500},
                status="active",
            )
        )
        db.commit()
    results = run_concurrent(
        sessions, lambda db, i: marketing.redeem_coupon(db, db.get(User, 1), "CPN2")["status"]
    )
    assert len([r for r in results if r[0] == "ok"]) == 1
    with sessions() as db:
        buckets = db.scalars(select(AIWalletBucket).where(AIWalletBucket.user_id == 1)).all()
        assert len(buckets) == 1
        assert buckets[0].available == 500


# ---------------------------------------------------------------- 人工订单
def add_product(factory, **overrides):
    values = {
        "id": 1,
        "sku": "sku1",
        "kind": "membership",
        "title": "会员",
        "price_cents": 100,
        "active": 1,
        "purchase_limit_per_user": 1,
        "days": 30,
    }
    values.update(overrides)
    with factory() as db:
        db.add(CommerceProduct(**values))
        db.commit()


def test_manual_order_concurrent_respects_purchase_limit(sessions):
    add_product(sessions)
    results = run_concurrent(
        sessions,
        lambda db, i: operations.create_manual_order(
            db, SETTINGS, db.get(User, 2), "sku1", f"m{i}"
        ).order_no,
    )
    assert len([r for r in results if r[0] == "ok"]) == 1
    assert all(r[1:] == (409, 40901) for r in results if r[0] == "api")
    with sessions() as db:
        count = db.scalar(
            select(func.count(CommerceManualOrder.id)).where(CommerceManualOrder.user_id == 2)
        )
        assert count == 1


def test_manual_order_concurrent_same_idempotency_key(sessions):
    add_product(sessions)
    results = run_concurrent(
        sessions,
        lambda db, i: operations.create_manual_order(
            db, SETTINGS, db.get(User, 3), "sku1", "same-key"
        ).order_no,
    )
    assert all(r[0] == "ok" for r in results), results
    assert len({r[1] for r in results}) == 1
    with sessions() as db:
        count = db.scalar(
            select(func.count(CommerceManualOrder.id)).where(CommerceManualOrder.user_id == 3)
        )
        assert count == 1


# ---------------------------------------------------------------- 同步写路径
def test_sync_concurrent_same_record_one_wins_other_conflicts(sessions):
    def submit(db, i):
        return execute_commands(
            db,
            1,
            {
                "operationId": f"op-{i}",
                "changes": [
                    {
                        "id": "subject-1",
                        "expectedRevision": 0,
                        "record": {"id": "subject-1", "type": "subject", "name": f"科目{i}"},
                    }
                ],
            },
        )["operationId"]

    results = run_concurrent(sessions, submit, n=4)
    assert len([r for r in results if r[0] == "ok"]) == 1
    assert all(r[1:] == (409, 40902) for r in results if r[0] == "api")
