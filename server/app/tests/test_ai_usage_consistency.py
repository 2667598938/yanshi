"""Only coherent OpenAI-compatible totals may settle a nonempty text reply."""

import json

import pytest
from test_ai_isolated_wallet import (
    balance,
    enable_free_ai,
    enable_native,
    events,
    send,
    wallet,
    wallet_database,
)
from test_ai_platform_gateway import data, upstream
from test_ai_protocol_contract import provider
from test_ai_supplier_budget import budgets, usage
from test_ai_wallet_statements import report, statement

from app.models import AIMessage
from app.models.ai import AIFreeReservation
from app.modules.ai.services import ai_providers
from app.modules.ai.services.ai_provider_sse import openai_text
from app.modules.ai.services.ai_providers import ProviderError

CONFLICTS = [
    {"total_tokens": 999},
    {"prompt_tokens_details": {"cached_tokens": 11}},
    {"completion_tokens_details": {"reasoning_tokens": 4}},
]


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("fields", CONFLICTS)
def test_inconsistent_counts_never_settle_or_release_sent_holds(wallet, upstream, native, fields):
    _, _, _, _, _, _, sessions = wallet
    if native:
        channel, _ = enable_free_ai(wallet, token_limit=2000, budget_minor=4)
        enable_native(wallet)
    else:
        channel = budgets(wallet, daily=4)
    reference = "unverified-usage"
    upstream[2].update(usage_fields=fields, request_id=reference)
    frames = events(send(wallet, "first"))
    terminal = frames[-1]
    receipt = terminal["receipt"]
    assert terminal["type"] == "error" and receipt["reason"] == "usage_unverified"
    assert receipt["debited_units"] == 0 and "provider_request_id" not in receipt
    if native:
        assert terminal["discard_provisional"]
    else:
        assert not any(item["type"] == "delta" for item in frames)
        assert balance(wallet)["available"] == 2000 and usage(wallet)["held_minor"] == 4
    assert events(send(wallet, "first"))[-1]["receipt"] == receipt
    assert send(wallet, "another").status_code == 429
    assert len(upstream[0]) == 1
    run_id = receipt["run_id"]
    view = report(wallet, run_id)
    assert view["consistent"] and view["provider_usage_quality"] == "unknown"
    assert view["provider_request_id"] == reference
    assert view["estimated_supplier_cost_minor"] is view["supplier_cost_minor"] is None
    bill = data(statement(wallet, channel, reference, amount=0))
    assert bill["free_run_id" if native else "wallet_run_id"] == run_id
    after = report(wallet, run_id)
    assert after["supplier_cost_minor"] == 0 and after["ledger_debited_units"] == 0
    assert after["provider_usage_quality"] == "unknown"
    with sessions() as db:
        assert db.get(AIMessage, terminal["message_id"]).content == ""
        if native:
            hold = db.get(AIFreeReservation, run_id)
            assert hold.actual_tokens is None and hold.state == "awaiting_statement"


@pytest.mark.parametrize(
    "fields",
    [
        *CONFLICTS,
        {"total_tokens": 13.0},
        {"prompt_tokens_details": {"cached_tokens": True}},
        {"completion_tokens_details": {"reasoning_tokens": -1}},
        {"completion_tokens_details": "invalid"},
    ],
)
def test_conflicts_fail_text_probe_but_keep_diagnostic_counts(monkeypatch, fields):
    raw = {
        "choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 3, **fields},
    }
    monkeypatch.setattr(ai_providers, "request_json", lambda *a, **kw: (raw, "safe-ref"))
    with pytest.raises(ProviderError, match="upstream_protocol_error") as caught:
        provider().probe("fixture", "text")
    assert caught.value.reported_usage[:2] == (10, 3)
    assert caught.value.request_id == "safe-ref"


@pytest.mark.parametrize("total", [True, False])
def test_inclusive_details_and_optional_total_never_double_count(monkeypatch, total):
    counts = {
        "prompt_tokens": 10,
        "completion_tokens": 3,
        "prompt_tokens_details": {"cached_tokens": 10},
        "completion_tokens_details": {"reasoning_tokens": 3, "text_tokens": 3},
    }
    if total:
        counts["total_tokens"] = 13
    text = {"content": "OK"}
    raw = {"choices": [{"message": text, "finish_reason": "stop"}], "usage": counts}
    monkeypatch.setattr(ai_providers, "request_json", lambda *a, **kw: (raw, "safe-ref"))
    client = provider()
    assert client.complete_text("fixture", [{"role": "user", "content": "OK"}], 32)[1:3] == (10, 3)
    chunk = {"choices": [{"delta": text, "finish_reason": "stop"}], "usage": counts}
    assert openai_text([json.dumps(chunk), "[DONE]"], client, "fixture", None)[1:3] == (10, 3)


def test_known_probe_overrun_takes_precedence_over_a_conflicting_total(monkeypatch):
    raw = {
        "choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 33, "total_tokens": 12},
    }
    monkeypatch.setattr(ai_providers, "request_json", lambda *a, **kw: (raw, "safe-ref"))
    status, counts, reference, _ = provider().probe("fixture", "text", max_output_tokens=32)
    assert status == "truncated" and counts[:2] == (10, 33) and reference == "safe-ref"
