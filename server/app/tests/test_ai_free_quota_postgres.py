"""Opt-in concurrency check against a disposable PostgreSQL database at Alembic head."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, make_url, select, text
from sqlalchemy.orm import sessionmaker

from app.errors import ApiError
from app.models import Config, User
from app.models.ai import AIFreeReservation, AIPlatformConnection, AIPlatformModel, AIWalletRun
from app.modules.ai.services import ai_free_budget
from app.time import utcnow


def test_postgres_reserves_only_one_remaining_daily_request():
    dsn = os.getenv("YANSHI_TEST_POSTGRES_URL")
    if not dsn:
        pytest.skip("Requires the disposable PostgreSQL quota database")
    url = make_url(dsn)
    assert url.get_backend_name() == "postgresql"
    assert url.database == "yanshi_ai_quotas_synthetic"
    assert url.host is None and url.query.get("host", "").startswith("/tmp/")
    engine = create_engine(url)
    sessions = sessionmaker(engine, expire_on_commit=False)
    at = utcnow()

    def reserve_run(db, request_key, user_id, model_id, connection_id):
        run = AIWalletRun(
            id=str(uuid4()),
            user_id=user_id,
            model_id=model_id,
            request_key=request_key,
            request_hash="0" * 64,
            policy={"input_max": 10, "max_output": 10},
            allocation=[],
            quoted_max=0,
            expires_at=at + timedelta(minutes=1),
        )
        db.add(run)
        db.flush()
        ai_free_budget.reserve(db, run, connection_id, at)
        return run.id

    try:
        with sessions.begin() as db:
            assert db.scalar(text("SELECT current_database()")) == "yanshi_ai_quotas_synthetic"
            user = User(
                email="quota-member@test.invalid", password_hash="unused", nickname="Quota member"
            )
            connection = AIPlatformConnection(
                id=str(uuid4()),
                name="Quota fixture",
                protocol="openai_compatible",
                base_url="https://test.invalid",
                key_cipher="unused",
                enabled=True,
            )
            db.add_all([user, connection])
            db.flush()
            model = AIPlatformModel(
                id=str(uuid4()),
                connection_id=connection.id,
                provider_model_id="text",
                name="Text fixture",
            )
            db.add(model)
            budget = {"currency": "USD", "daily_minor": 100, "warning_percent": 80}
            for key, policy in (
                ("ai_free_limits:user:default", {"daily_tokens": 400, "daily_requests": 1}),
                ("ai_free_limits:platform", budget),
                (f"ai_free_limits:connection:{connection.id}", budget),
                (f"ai_free_limits:model:{model.id}", {**budget, "max_request_minor": 4}),
            ):
                db.add(Config(config_key=key, config_value=json.dumps(policy)))

        barrier = Barrier(2, timeout=10)

        def competing_request(key):
            with sessions() as db:
                pid = db.scalar(text("SELECT pg_backend_pid()"))
                db.execute(text("SET LOCAL statement_timeout = '10s'"))
                barrier.wait()
                try:
                    reservation = reserve_run(db, key, user.id, model.id, connection.id)
                    db.commit()
                    return pid, reservation
                except ApiError as rejected:
                    db.rollback()
                    assert (rejected.status, rejected.code) == (429, 42925)
                    return pid, None

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(competing_request, "request-one")
            second = pool.submit(competing_request, "request-two")
            outcomes = [first.result(timeout=15), second.result(timeout=15)]
        assert len({pid for pid, _ in outcomes}) == 2
        (winner,) = [run_id for _, run_id in outcomes if run_id is not None]

        with sessions.begin() as db:
            assert db.scalars(select(AIWalletRun.id)).all() == [winner]
            assert db.scalars(select(AIFreeReservation.state)).all() == ["reserved"]
            ai_free_budget.finish(db, db.get(AIWalletRun, winner))
        with sessions.begin() as db:
            replacement = reserve_run(db, "replacement", user.id, model.id, connection.id)
        with sessions() as db:
            assert db.get(AIFreeReservation, winner).state == "released"
            assert db.get(AIFreeReservation, replacement).state == "reserved"
    finally:
        engine.dispose()
