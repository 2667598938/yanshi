"""Supplier statements never settle or reopen a user's wallet run."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select
from test_ai_gateway_failover import fail_first_dns, setup_routes
from test_ai_isolated_wallet import balance, events, grant, send, wallet, wallet_database
from test_ai_platform_gateway import ADMIN, AI, KEY, data, upstream

from app.models.ai import AIPlatformAudit, AIPlatformModel, AIWalletRun


def configure(wallet, rates=True):
    _, _, _, _, _, model_id, sessions = wallet
    grant(wallet, 2000)
    with sessions.begin() as db:
        model = db.get(AIPlatformModel, model_id)
        if rates:
            model.supplier_rates = {
                "currency": "USD",
                "input_minor_per_million": 100000,
                "output_minor_per_million": 200000,
            }
        return model.connection_id


def statement(wallet, channel, reference, line="1", amount=2, currency="USD", member=False):
    client, admin, user, *_ = wallet
    return client.post(
        f"{ADMIN}/connections/{channel}/statement-entries",
        headers=user if member else admin,
        json={
            "statement_ref": "synthetic",
            "line_ref": line,
            "provider_request_id": reference,
            "amount_minor": amount,
            "currency": currency,
        },
    )


def report(wallet, run_id):
    return data(wallet[0].get(f"{ADMIN}/wallet/reconciliation/runs/{run_id}", headers=wallet[1]))


def test_zero_bill_and_replay_preserve_original_debit_and_rate_snapshot(wallet, upstream):
    client, _, member, _, _, model_id, sessions = wallet
    channel = configure(wallet)
    upstream[2]["request_id"] = reference = "wallet-paid-1"
    result = events(send(wallet, "quoted"))[-1]["receipt"]
    run_id = result["run_id"]
    assert "provider_request_id" not in result and result["debited_units"] == 13
    with sessions.begin() as db:
        db.get(AIPlatformModel, model_id).supplier_rates = None
    before = balance(wallet)
    assert statement(wallet, channel, reference, member=True).status_code == 403
    wrong = data(statement(wallet, channel, reference, line="wrong", currency="EUR"))
    assert wrong["status"] == "currency_mismatch" and wrong["wallet_run_id"] is None
    with ThreadPoolExecutor(2) as pool:
        first, replay = pool.map(
            lambda _: data(statement(wallet, channel, reference, amount=0)), range(2)
        )
    assert first == replay and first["wallet_run_id"] == run_id
    assert first["status"] == "amount_difference"
    assert first["attempt_id"] is None and first["free_run_id"] is None
    assert statement(wallet, channel, reference, amount=1).status_code == 409
    duplicate = data(statement(wallet, channel, reference, line="dup"))
    assert duplicate["status"] == "already_reconciled" and duplicate["wallet_run_id"] is None
    view = report(wallet, run_id)
    assert view["supplier_cost_minor"] == 0 and view["supplier_currency"] == "USD"
    assert view["estimated_supplier_cost_minor"] == 2 and view["provider_request_id"] == reference
    assert view["supplier_statement_id"] == first["id"] and view["consistent"]
    assert view["ledger_debited_units"] == 13
    assert events(send(wallet, "quoted"))[-1]["receipt"] == result
    assert balance(wallet) == before and len(upstream[0]) == 1
    public = data(client.get(f"{AI}/runs/{run_id}/receipt", headers=member))
    assert "provider_request_id" not in public and "supplier_cost_minor" not in public
    with sessions() as db:
        logs = db.scalars(
            select(AIPlatformAudit).where(AIPlatformAudit.action == "supplier.statement")
        )
        assert sum(log.changes.get("wallet_run_id") == run_id for log in logs) == 1


def test_wallet_bill_follows_only_the_dispatched_fallback(wallet, upstream, monkeypatch):
    source, target, backup = setup_routes(wallet)
    upstream[2]["request_id"] = reference = "fallback-only"
    fail_first_dns(monkeypatch)
    result = events(send(wallet, "fallback", model_id="auto"))[-1]["receipt"]
    assert result["model_id"] == backup and result["fallback_used"]
    assert data(statement(wallet, source, reference))["status"] == "unmatched"
    row = data(statement(wallet, target, reference))
    assert row["status"] == "matched" and row["wallet_run_id"] == result["run_id"]
    assert len(upstream[0]) == 1 and report(wallet, result["run_id"])["supplier_cost_minor"] == 2


def test_collision_with_admin_probe_never_matches_a_wallet_bill(wallet, upstream):
    client, admin, _, _, _, model_id, _ = wallet
    channel = configure(wallet)
    upstream[2]["request_id"] = reference = "not-unique"
    result = events(send(wallet, "once"))[-1]["receipt"]
    settings = client.app.state.settings
    settings.ai_probe_currency = "USD"
    settings.ai_probe_daily_budget_minor = 100
    settings.ai_probe_daily_limit = 3
    path = f"{ADMIN}/models/{model_id}"
    data(client.patch(path, headers=admin, json={"probe_max_cost_minor": 10}))
    data(client.post(path + "/probe", headers=admin, json={"capability": "text"}))
    row = data(statement(wallet, channel, reference))
    assert row["status"] == "ambiguous" and row["wallet_run_id"] is None
    assert report(wallet, result["run_id"])["supplier_cost_minor"] is None


def test_unpriced_and_unsafe_headers_keep_cost_unconfirmed(wallet, upstream):
    channel = configure(wallet, rates=False)
    upstream[2]["request_id"] = "no-price"
    result = events(send(wallet, "no-price"))[-1]["receipt"]
    assert data(statement(wallet, channel, "no-price"))["status"] == "currency_unverified"
    assert report(wallet, result["run_id"])["supplier_cost_minor"] is None
    upstream[2]["request_id"] = KEY
    hidden = events(send(wallet, "hidden"))[-1]["receipt"]
    assert report(wallet, hidden["run_id"])["provider_request_id"] is None


def test_failed_wallet_run_keeps_safe_reference_without_debit(wallet, upstream):
    channel = configure(wallet)
    upstream[2].update(request_id="failed-paid", http_failure=(503, "unavailable"))
    result = events(send(wallet, "failed"))[-1]["receipt"]
    assert result["debited_units"] == 0
    row = data(statement(wallet, channel, "failed-paid"))
    assert row["status"] == "matched_no_estimate" and row["wallet_run_id"] == result["run_id"]
    assert balance(wallet)["available"] == 2000 and len(upstream[0]) == 1
    assert report(wallet, result["run_id"])["provider_usage_quality"] == "unknown"
