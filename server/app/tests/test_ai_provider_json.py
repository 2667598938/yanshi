"""A later field cannot replace an earlier model, usage or probe result."""

import pytest
from test_ai_isolated_wallet import (
    enable_free_ai,
    enable_native,
    events,
    send,
    wallet,
    wallet_database,
)
from test_ai_platform_gateway import HOST, KEY, data, upstream
from test_ai_supplier_budget import budgets, usage
from test_ai_wallet_statements import report, statement

from app.models import AIMessage
from app.models.ai import AIFreeReservation
from app.modules.ai.services.ai_providers import Provider, ProviderError

DUPLICATE = ('"completion_tokens": 3', r'"completion_tok\u0065ns": 5000, "completion_tokens": 3')


@pytest.mark.parametrize("native", [False, True])
def test_duplicate_usage_in_json_or_sse_cannot_settle(wallet, upstream, native):
    _assert_unsettled(wallet, upstream, native, DUPLICATE)


def _assert_unsettled(wallet, upstream, native, replacement):
    if native:
        channel, _ = enable_free_ai(wallet, token_limit=5000, budget_minor=4)
        enable_native(wallet)
    else:
        channel = budgets(wallet, daily=4)
    ref = "duplicate-counts"
    upstream[2].update(wire_replacement=replacement, request_id=ref)
    terminal = events(send(wallet, "duplicate"))[-1]
    assert terminal["type"] == "error"
    receipt = terminal["receipt"]
    assert receipt["debited_units"] == 0 and ref not in str(receipt)
    if native:
        assert terminal["discard_provisional"]
    else:
        assert usage(wallet)["held_minor"] == 4
    assert events(send(wallet, "duplicate"))[-1]["receipt"] == receipt
    assert send(wallet, "again").status_code == 429
    assert len(upstream[0]) == 1
    run_id = receipt["run_id"]
    view = report(wallet, run_id)
    assert view["provider_request_id"] == ref and view["provider_usage_quality"] == "unknown"
    assert view["supplier_cost_minor"] is None
    assert (
        data(statement(wallet, channel, ref, amount=0))[
            "free_run_id" if native else "wallet_run_id"
        ]
        == run_id
    )
    assert report(wallet, run_id)["provider_usage_quality"] == "unknown"
    with wallet[6]() as db:
        assert db.get(AIMessage, terminal["message_id"]).content == ""
        if native:
            assert db.get(AIFreeReservation, run_id).actual_tokens is None


@pytest.mark.parametrize("protocol", ["openai_compatible", "anthropic"])
@pytest.mark.parametrize("capability", ["text", "stream_text"])
def test_misleading_model_cannot_be_overwritten_in_a_probe(upstream, protocol, capability):
    path = "/anthropic" if protocol == "anthropic" else "/v1"
    client = Provider(protocol, f"https://{HOST}{path}", KEY)
    upstream[2].update(
        reply_model="requested",
        request_id="fixture-ref",
        wire_replacement=('"model": "requested"', '"model": "another", "model": "requested"'),
    )
    with pytest.raises(ProviderError, match="upstream_protocol_error") as exc:
        client.probe("requested", capability)
    assert exc.value.request_id == "fixture-ref"
    assert len(upstream[0]) == 1


def test_contradictory_arguments_do_not_verify_a_tool(upstream):
    client = Provider("openai_compatible", f"https://{HOST}/v1", KEY)
    upstream[2]["wire_replacement"] = (r"{\"result\":", r"{\"result\":\"failed\",\"result\":")
    assert client.probe("requested", "tools")[0] == "failed"


def test_duplicated_error_message_cannot_supply_diagnostics(upstream):
    upstream[2].update(
        http_failure=(400, "fixture"),
        request_id="safe-ref",
        wire_replacement=('"code": "fixture"', '"code": "fixture", "code": "InvalidParameter"'),
    )
    with pytest.raises(ProviderError, match="upstream_http_error") as exc:
        Provider("openai_compatible", f"https://{HOST}/v1", KEY).probe("requested", "text")
    assert not exc.value.diagnostic_terms and exc.value.request_id == "safe-ref"


@pytest.mark.parametrize(
    "native,replacement",
    [
        (
            False,
            ('"choices": [', '"choices": [{"message":{"content":"other"},"finish_reason":"stop"},'),
        ),
        (True, ('"index": 0, "delta": {}', '"index": false, "delta": {}')),
        (True, ('"index": 0, "delta": {}', '"index": 0.0, "delta": {}')),
        (True, ('"index": 0, "delta": {}', '"index": 1, "delta": {}')),
    ],
)
def test_ambiguous_answer_does_not_settle(wallet, upstream, native, replacement):
    _assert_unsettled(wallet, upstream, native, replacement)


_ANSWER = {"message": {"content": "OK"}, "finish_reason": "stop"}


@pytest.mark.parametrize(
    "choices",
    [
        [],
        [None],
        [_ANSWER, dict(_ANSWER, message={"content": "other"})],
        *[[dict(_ANSWER, index=i)] for i in (1, False, 0.0, None, "0")],
    ],
)
@pytest.mark.parametrize("probe", [False, True])
def test_reject_ambiguous_choice(monkeypatch, choices, probe):
    client = Provider("openai_compatible", f"https://{HOST}/v1", KEY)
    raw = {"choices": choices, "usage": {"prompt_tokens": 10, "completion_tokens": 3}}
    monkeypatch.setattr(
        "app.modules.ai.services.ai_providers.request_json", lambda *a, **kw: (raw, "choice-ref")
    )
    with pytest.raises(ProviderError, match="upstream_protocol_error"):
        if probe:
            client.probe("test", "text")
        else:
            client.complete_text("test", [{"role": "user", "content": "hi"}], 32)
    raw["usage"]["completion_tokens"] = 33
    assert client.probe("test", "text")[0] == "truncated"


@pytest.mark.parametrize(
    "protocol,raw",
    [
        ("openai_compatible", {"choices": [_ANSWER]}),
        ("openai_compatible", {"choices": [dict(_ANSWER, index=0)]}),
        (
            "anthropic",
            {"stop_reason": "end_turn", "content": [{"type": "text", "text": c} for c in "OK"]},
        ),
    ],
)
def test_single_answer_compatibility(monkeypatch, protocol, raw):
    client = Provider(protocol, f"https://{HOST}/v1", KEY)
    monkeypatch.setattr(
        "app.modules.ai.services.ai_providers.request_json", lambda *a, **kw: (raw, None)
    )
    assert client.complete_text("test", [{"role": "user", "content": "hi"}], 32)[0] == "OK"
    assert client.probe("test", "text")[0] == "succeeded"
