"""Cross-path reconciliation and rollback checks using disposable databases and TLS."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, get_ident

import pytest
from alembic.config import Config
from sqlalchemy import event, select, text
from test_ai_isolated_wallet import enable_free_ai, events, send, wallet, wallet_database
from test_ai_platform_gateway import ADMIN, data, upstream
from test_ai_wallet_statements import balance, configure, report, statement

from alembic import command
from app.models.ai import AIPlatformConnection, AIPlatformStatementEntry, AIWalletRun
from app.modules.ai.services import ai_usage


def probe(wallet):
    client, admin, _, _, _, model_id, _ = wallet
    settings = client.app.state.settings
    settings.ai_probe_currency = "USD"
    settings.ai_probe_daily_budget_minor = 100
    settings.ai_probe_daily_limit = 3
    path = f"{ADMIN}/models/{model_id}"
    data(client.patch(path, headers=admin, json={"probe_max_cost_minor": 10}))
    return data(client.post(path + "/probe", headers=admin, json={"capability": "text"}))


@pytest.mark.parametrize("other", ["free", "wallet", "all"])
def test_duplicate_reference_across_paths_never_guesses_or_changes_credits(wallet, upstream, other):
    channel = configure(wallet)
    upstream[2]["request_id"] = reference = "shared-reference"
    paid = events(send(wallet, "paid"))[-1]["receipt"]
    if other == "wallet":
        events(send(wallet, "second-paid"))
    else:
        enable_free_ai(wallet)
        events(send(wallet, "free"))
        if other == "all":
            probe(wallet)
    before = balance(wallet)
    result = data(statement(wallet, channel, reference))
    assert result["status"] == "ambiguous"
    assert all(result[key] is None for key in ("wallet_run_id", "free_run_id", "attempt_id"))
    assert report(wallet, paid["run_id"])["supplier_cost_minor"] is None
    assert balance(wallet) == before


def test_two_different_statement_lines_cannot_both_claim_one_wallet_run(wallet, upstream):
    channel = configure(wallet)
    upstream[2]["request_id"] = reference = "one-charge-two-lines"
    paid = events(send(wallet, "one-charge"))[-1]["receipt"]
    before = balance(wallet)
    with ThreadPoolExecutor(2) as pool:
        rows = list(
            pool.map(lambda line: data(statement(wallet, channel, reference, line)), ("a", "b"))
        )
    assert sorted(row["status"] for row in rows) == ["already_reconciled", "matched"]
    assert sum(row["wallet_run_id"] == paid["run_id"] for row in rows) == 1
    assert balance(wallet) == before
    assert report(wallet, paid["run_id"])["ledger_debited_units"] == paid["debited_units"]


def test_unfinished_statement_can_be_replayed_after_settlement(wallet, upstream):
    _, _, _, _, _, _, sessions = wallet
    channel = configure(wallet)
    _, _, controls, arrived, resume = upstream
    controls.update(hold=True, request_id="pending-header")
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(send, wallet, "pending")
        try:
            assert arrived.wait(timeout=10)
            with sessions() as db:
                run_id = db.scalar(select(AIWalletRun.id).where(AIWalletRun.state == "reserved"))
            ai_usage.record_provider_reference(sessions, run_id, "pending-header")
            first = data(statement(wallet, channel, "pending-header"))
            assert first["status"] == "unmatched" and first["wallet_run_id"] is None
        finally:
            resume.set()
        receipt = events(pending.result(timeout=15))[-1]["receipt"]
    before = balance(wallet)
    final = data(statement(wallet, channel, "pending-header"))
    assert final["id"] == first["id"] and final["status"] == "matched"
    assert final["wallet_run_id"] == receipt["run_id"] == run_id
    assert balance(wallet) == before


@pytest.mark.parametrize("supplier_limits", [False, True])
def test_postgres_cancellation_and_late_reference_use_the_same_lock_order(
    wallet, upstream, monkeypatch, supplier_limits
):
    client, _, member, _, _, _, sessions = wallet
    engine = client.app.state.engine
    if engine.dialect.name != "postgresql":
        pytest.skip("Requires AI_WALLET_TEST_DATABASE_URL pointing to disposable PostgreSQL")
    channel = configure(wallet)
    if supplier_limits:
        for scope, target in (
            ("platform", "default"),
            ("providers", channel),
            ("models", wallet[5]),
        ):
            policy = {"currency": "USD", "daily_minor": 1000, "warning_percent": 80}
            if scope == "models":
                policy["max_request_minor"] = 100
            data(
                client.put(
                    f"{ADMIN}/supplier-budgets/policies/{scope}/{target}",
                    headers=wallet[1],
                    json=policy,
                )
            )
    with sessions.begin() as db:
        db.get(AIPlatformConnection, channel).traffic_policy = {
            "requests_per_minute": 0 if supplier_limits else 100,
            "failure_threshold": 0,
            "cooldown_seconds": 60,
        }
    reference_locked, cancel_waiting = Event(), Event()
    callback_thread = []
    original_lock = ai_usage.lock_configuration

    def hold_reference_lock(db):
        routing = original_lock(db)
        callback_thread.append(get_ident())
        reference_locked.set()
        assert cancel_waiting.wait(timeout=10)
        return routing

    def before_statement(conn, cursor, sql, params, context, many):
        if (
            reference_locked.is_set()
            and get_ident() not in callback_thread
            and sql.startswith("INSERT INTO ai_platform_routing")
        ):
            cancel_waiting.set()

    upstream[2].update(hold=True, request_id="cancel-race")
    _, _, _, arrived, resume = upstream
    event.listen(engine, "before_cursor_execute", before_statement)
    with ThreadPoolExecutor(3) as pool:
        generation = pool.submit(send, wallet, "cancel-race")
        try:
            assert arrived.wait(timeout=10)
            with sessions() as db:
                run = db.scalar(select(AIWalletRun).where(AIWalletRun.state == "reserved"))
                run_id, message_id = run.id, run.message_id
                assert run.policy.get("traffic_epoch") or run.policy.get("supplier_budget")
            monkeypatch.setattr(ai_usage, "lock_configuration", hold_reference_lock)
            callback = pool.submit(
                ai_usage.record_provider_reference, sessions, run_id, "cancel-race"
            )
            assert reference_locked.wait(timeout=10)
            canceled = pool.submit(
                client.post,
                f"/api/v1/ai/messages/{message_id}/cancel",
                headers=member,
                json={"run_id": run_id},
            )
            assert data(canceled.result(timeout=15))["state"] == "canceled"
            callback.result(timeout=15)
        finally:
            cancel_waiting.set()
            event.remove(engine, "before_cursor_execute", before_statement)
            monkeypatch.setattr(ai_usage, "lock_configuration", original_lock)
            resume.set()
        receipt = events(generation.result(timeout=15))[-1]["receipt"]
    assert receipt["state"] == "canceled" and receipt["debited_units"] == 0
    assert balance(wallet)["available"] == 2000
    view = report(wallet, run_id)
    assert view["provider_request_id"] == "cancel-race" and view["consistent"]
    assert data(statement(wallet, channel, "cancel-race"))["wallet_run_id"] == run_id


def test_rollback_preserves_all_three_statement_types_and_the_user_ledger(
    wallet, upstream, monkeypatch
):
    client, _, _, _, _, _, sessions = wallet
    channel = configure(wallet)
    upstream[2]["request_id"] = "rollback-paid"
    paid = events(send(wallet, "paid"))[-1]["receipt"]
    paid_bill = data(statement(wallet, channel, "rollback-paid", "paid"))
    enable_free_ai(wallet)
    upstream[2]["request_id"] = "rollback-free"
    free = events(send(wallet, "free"))[-1]["receipt"]
    free_bill = data(statement(wallet, channel, "rollback-free", "free"))
    upstream[2]["request_id"] = "rollback-probe"
    probe(wallet)
    probe_bill = data(statement(wallet, channel, "rollback-probe", "probe"))
    assert paid_bill["wallet_run_id"] == paid["run_id"]
    assert free_bill["free_run_id"] == free["run_id"]
    assert probe_bill["attempt_id"] is not None
    before = balance(wallet)
    server = Path(__file__).resolve().parents[2]
    cfg = Config(str(server / "alembic.ini"))
    cfg.set_main_option("script_location", str(server / "alembic"))
    monkeypatch.setenv("DATABASE_URL", client.app.state.settings.database_url)
    # The application fixture creates the exact head metadata; stamp it before the roundtrip.
    command.stamp(cfg, "head")
    command.downgrade(cfg, "6b2f53ce84bd")
    with client.app.state.engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT id, status, attempt_id, free_run_id, amount_minor FROM ai_platform_statement_entries ORDER BY id"
            )
        ).all()
        assert len(rows) == 3 and rows[0].status == "unmatched"
        assert (
            rows[1].free_run_id == free["run_id"] and rows[2].attempt_id == probe_bill["attempt_id"]
        )
        assert all(row.amount_minor == 2 for row in rows)
    command.upgrade(cfg, "head")
    command.check(cfg)
    with sessions() as db:
        rows = db.scalars(
            select(AIPlatformStatementEntry).order_by(AIPlatformStatementEntry.id)
        ).all()
        assert len(rows) == 3 and all(row.wallet_run_id is None for row in rows)
        assert db.get(AIWalletRun, paid["run_id"]).provider_request_id is None
    assert balance(wallet) == before
    assert report(wallet, paid["run_id"])["supplier_cost_minor"] is None
