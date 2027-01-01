"""A worker can cross a budget or lease boundary while waiting for configuration."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

import pytest
from sqlalchemy import event
from test_ai_gateway_failover import setup_routes
from test_ai_isolated_wallet import (
    balance,
    enable_free_ai,
    grant,
    send,
    wallet,
    wallet_database,
)
from test_ai_platform_gateway import AI, data, upstream
from test_ai_supplier_budget import budgets

from app.errors import ApiError
from app.models import User
from app.models.ai import AIFreeReservation, AIPlatformConnection, AIWalletQuote
from app.schemas.ai import AIPlatformChatInput
from app.services import ai_model_governance, ai_traffic, ai_wallet
from app.time import utcnow


def queue(wallet):
    client, _, _, _, uid, model, sessions = wallet
    with sessions() as db:
        db.info["settings"] = client.app.state.settings
        run, _, _ = ai_wallet.begin_run(
            db, db.get(User, uid), AIPlatformChatInput(model_id=model, content="ok"), "waiting"
        )
        return run.id


def advance_on_config_lock(engine, monkeypatch, before, after):
    instant = before

    def acquired(conn, cursor, sql, params, context, many):
        nonlocal instant
        if "FROM ai_platform_routing" in sql:
            instant = after

    monkeypatch.setattr(ai_wallet, "utcnow", lambda: instant)
    event.listen(engine, "after_cursor_execute", acquired)
    return acquired


@pytest.mark.parametrize("free", [True, False])
@pytest.mark.parametrize("midnight", [True, False])
def test_dispatch_uses_lock_time_for_day_and_expiry(wallet, upstream, monkeypatch, free, midnight):
    client, _, _, _, uid, _, sessions = wallet
    if free:
        enable_free_ai(wallet)
    else:
        budgets(wallet)
    before = utcnow().replace(hour=23, minute=59, second=59, microsecond=0) - timedelta(days=1)
    if not midnight:
        before = before.replace(hour=12, minute=0, second=0)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: before)
    run_id = queue(wallet)
    after = before + timedelta(seconds=1 if midnight else 60)
    engine = client.app.state.engine
    listener = advance_on_config_lock(engine, monkeypatch, before, after)
    try:
        with sessions() as db:
            db.info["settings"] = client.app.state.settings
            assert ai_wallet.claim_dispatch(db, uid, run_id) is None
            run = ai_wallet.finish(db, uid, run_id, reason="interrupted")
            assert run.dispatched_at is None and run.debited == 0
            assert run.reason == ("interrupted" if midnight else "expired")
            if free:
                assert db.get(AIFreeReservation, run_id).state == "released"
            else:
                assert run.policy["supplier_budget"]["state"] == "released"
                assert balance(wallet)["available"] == 2000
    finally:
        event.remove(engine, "after_cursor_execute", listener)
    assert not upstream[0]


def test_quote_expiring_while_waiting_cannot_be_redeemed(wallet, upstream, monkeypatch):
    client, _, member, _, _, model, sessions = wallet
    grant(wallet, 1000)
    quote = data(
        client.post(AI + "/quotes", headers=member, json={"model_id": model, "content": "ok"})
    )
    with sessions() as db:
        expires = db.get(AIWalletQuote, quote["quote_id"]).expires_at
    engine = client.app.state.engine
    listener = advance_on_config_lock(engine, monkeypatch, expires - timedelta(seconds=1), expires)
    try:
        response = send(wallet, "stale", quote_id=quote["quote_id"])
        assert response.status_code == 409 and response.json()["code"] == 40923
    finally:
        event.remove(engine, "after_cursor_execute", listener)
    with sessions() as db:
        assert db.get(AIWalletQuote, quote["quote_id"]).run_id is None
    assert not upstream[0] and balance(wallet)["available"] == 1000


def test_postgres_worker_waiting_on_configuration_cannot_dispatch_yesterdays_hold(
    wallet, upstream, monkeypatch
):
    client, _, _, _, uid, _, sessions = wallet
    engine = client.app.state.engine
    if engine.dialect.name != "postgresql":
        pytest.skip("Requires a disposable PostgreSQL wallet database")
    enable_free_ai(wallet)
    now = utcnow().replace(hour=23, minute=59, second=59, microsecond=0) - timedelta(days=1)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: now)
    run_id = queue(wallet)
    waiting = Event()

    def attempting_lock(conn, cursor, sql, params, context, many):
        if "FROM ai_platform_routing" in sql and "FOR UPDATE" in sql:
            waiting.set()

    def dispatch():
        with sessions() as db:
            db.info["settings"] = client.app.state.settings
            return ai_wallet.claim_dispatch(db, uid, run_id)

    with ThreadPoolExecutor(1) as pool:
        with sessions.begin() as owner:
            ai_model_governance.lock_configuration(owner)
            event.listen(engine, "before_cursor_execute", attempting_lock)
            try:
                result = pool.submit(dispatch)
                assert waiting.wait(timeout=3)
                assert not result.done()
                now += timedelta(seconds=1)
            finally:
                event.remove(engine, "before_cursor_execute", attempting_lock)
        assert result.result(timeout=8) is None
    with sessions() as db:
        assert ai_wallet.finish(db, uid, run_id, reason="interrupted").dispatched_at is None
    assert not upstream[0]


def test_quote_lifetime_starts_after_config_lock(wallet, upstream, monkeypatch):
    client, _, member, _, _, model, sessions = wallet
    grant(wallet, 1000)
    before = utcnow()
    after = before + timedelta(seconds=3)
    engine = client.app.state.engine
    listener = advance_on_config_lock(engine, monkeypatch, before, after)
    try:
        body = {"model_id": model, "content": "ok"}
        quote = data(client.post(AI + "/quotes", headers=member, json=body))
    finally:
        event.remove(engine, "after_cursor_execute", listener)
    with sessions() as db:
        assert (
            db.get(AIWalletQuote, quote["quote_id"]).expires_at == after + ai_wallet.QUOTE_LIFETIME
        )
    assert not upstream[0] and balance(wallet)["reserved"] == 0


def test_worker_cannot_overwrite_a_full_new_minute_with_old_time(wallet, upstream, monkeypatch):
    client, _, _, _, uid, _, sessions = wallet
    source, _, _ = setup_routes(wallet, rpm=1)
    before = utcnow().replace(hour=12, minute=0, second=59) - timedelta(days=1)
    after = before + timedelta(seconds=1)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: before)
    run_id = queue(wallet)
    with sessions.begin() as db:
        ai_model_governance.lock_configuration(db)
        channel = db.get(AIPlatformConnection, source)
        ai_traffic.admit(channel, after, 60)
        full = dict(channel.traffic_state)
    engine = client.app.state.engine
    listener = advance_on_config_lock(engine, monkeypatch, before, after)
    try:
        with sessions() as db, pytest.raises(ApiError) as error:
            db.info["settings"] = client.app.state.settings
            ai_wallet.claim_dispatch(db, uid, run_id)
        assert error.value.code == 42927
    finally:
        event.remove(engine, "after_cursor_execute", listener)
    with sessions() as db:
        assert db.get(AIPlatformConnection, source).traffic_state == full
        assert ai_wallet.finish(db, uid, run_id, reason="channel_limit").dispatched_at is None
    assert not upstream[0] and balance(wallet)["available"] == 2000
