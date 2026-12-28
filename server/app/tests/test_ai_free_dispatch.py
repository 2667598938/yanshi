"""Policy changes between a free reservation and the worker's dispatch claim."""

import pytest
from test_ai_isolated_wallet import enable_free_ai, events, send, wallet, wallet_database
from test_ai_platform_gateway import ADMIN, data, upstream
from test_ai_wallet_statements import statement

from app.models.ai import AIFreeReservation
from app.modules.ai.services import ai_wallet

POLICIES = ADMIN + "/free-ai/policies"
USAGE = ADMIN + "/free-ai/usage"


@pytest.mark.parametrize(
    "change",
    ["requests", "tokens", "platform", "providers", "models", "currency", "ceiling", "removed"],
)
def test_worker_rechecks_free_limits_and_releases_only_unsent_run(
    wallet, upstream, monkeypatch, change
):
    client, admin, _, _, uid, model, sessions = wallet
    channel, budget = enable_free_ai(wallet, default_user=True, token_limit=2000, daily_requests=2)
    upstream[2]["request_id"] = "prior-free"
    prior = events(send(wallet, "prior"))[-1]["receipt"]
    assert prior["state"] == "succeeded"
    capture = ai_wallet.claim_dispatch

    def tighten_then_claim(db, user_id, run_id, **kwargs):
        # The new cap fits the queued request alone, but not today's first call as well.
        with sessions() as check:
            hold = check.get(AIFreeReservation, run_id)
            tokens = hold.token_ceiling
        scope, policy = {
            "requests": ("users/default", {"daily_tokens": 2000, "daily_requests": 1}),
            "tokens": (f"users/{uid}", {"daily_tokens": tokens}),
            "platform": ("platform/default", {**budget, "daily_minor": 7}),
            "providers": (f"providers/{channel}", {**budget, "daily_minor": 7}),
            "models": (
                f"models/{model}",
                {**budget, "daily_minor": 7, "max_request_minor": 4},
            ),
            "currency": ("platform/default", {**budget, "currency": "EUR"}),
            "ceiling": (f"models/{model}", {**budget, "max_request_minor": 3}),
            "removed": (f"models/{model}", budget),
        }[change]
        data(client.put(f"{POLICIES}/{scope}", headers=admin, json=policy))
        return capture(db, user_id, run_id, **kwargs)

    monkeypatch.setattr(ai_wallet, "claim_dispatch", tighten_then_claim)
    failed = events(send(wallet, "queued"))[-1]
    assert failed["type"] == "error" and failed["receipt"]["debited_units"] == 0
    assert events(send(wallet, "queued"))[-1]["receipt"] == failed["receipt"]
    assert len(upstream[0]) == 1
    with sessions() as db:
        assert db.get(AIFreeReservation, failed["run_id"]).state == "released"
        first = db.get(AIFreeReservation, prior["run_id"])
        assert first.state == "awaiting_statement" and first.provider_request_id == "prior-free"
    usage = data(client.get(f"{USAGE}/users/{uid}", headers=admin))
    assert usage["active_requests"] == usage["awaiting_statement"] == 1
    assert usage["held_tokens"] == 0 and usage["known_tokens"] > 0


def test_free_dispatch_counts_own_hold_once_and_keeps_original_ceiling(
    wallet, upstream, monkeypatch
):
    client, admin, _, _, _, model, _ = wallet
    channel, budget = enable_free_ai(wallet, token_limit=2000, daily_requests=2)
    upstream[2]["request_id"] = "already-billed"
    events(send(wallet, "prior"))
    assert data(statement(wallet, channel, "already-billed", amount=1))["free_run_id"]
    capture = ai_wallet.claim_dispatch

    def change_then_claim(db, *args, **kwargs):
        for scope, fields in (
            ("platform/default", {"daily_minor": 5}),
            (f"models/{model}", {"max_request_minor": 6}),
        ):
            data(client.put(f"{POLICIES}/{scope}", headers=admin, json={**budget, **fields}))
        return capture(db, *args, **kwargs)

    monkeypatch.setattr(ai_wallet, "claim_dispatch", change_then_claim)
    upstream[2]["request_id"] = "queued-free"
    assert events(send(wallet, "queued"))[-1]["receipt"]["state"] == "succeeded"
    usage = data(client.get(f"{USAGE}/platform/default", headers=admin))
    assert usage["held_minor"] == 4 and usage["matched_statement_minor"] == 1
    assert usage["active_requests"] == len(upstream[0]) == 2
