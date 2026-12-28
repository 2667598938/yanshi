"""Cumulative Messages counters must never rewind or double count on an SSE trailer."""

import json
from uuid import uuid4

import pytest
from test_ai_gateway_failover import fail_first_dns, setup_routes
from test_ai_isolated_wallet import events, send, wallet, wallet_database
from test_ai_platform_gateway import data, upstream
from test_ai_protocol_contract import provider
from test_ai_wallet_statements import report, statement

from app.models import AIMessage
from app.models.ai import AIFreeReservation
from app.modules.ai.services.ai_provider_sse import anthropic_text


def read_counts(start, final):
    frames = [
        {"type": "message_start", "message": {"usage": start}},
        {
            "type": "content_block_start",
            "index": 0,
            "content_block": {"type": "text", "text": "OK"},
        },
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": final},
        {"type": "message_stop"},
    ]
    return anthropic_text(map(json.dumps, frames), provider("anthropic"), "fixture", None)[1:3]


@pytest.mark.parametrize(
    ("field", "before", "after"),
    [
        ("input_tokens", 10, 9),
        ("output_tokens", 12, 11),
        ("cache_read_input_tokens", 5, 4),
        ("cache_creation_input_tokens", 3, 0),
        ("output_tokens", True, 10),
        ("input_tokens", -1, 2),
        ("cache_read_input_tokens", 0, False),
        ("output_tokens", "1", 3),
    ],
)
def test_invalid_cumulative_counts_are_unverified(field, before, after):
    start = {"input_tokens": 10, "output_tokens": 1, field: before}
    final = {"output_tokens": 3, field: after}
    assert read_counts(start, final) == (None, None)


@pytest.mark.parametrize(
    ("final", "expected"),
    [
        ({"output_tokens": 1}, (17, 1)),
        ({"output_tokens": 3, "input_tokens": 10, "cache_read_input_tokens": 5}, (17, 3)),
        ({"output_tokens": 4, "input_tokens": 12, "cache_creation_input_tokens": 3}, (20, 4)),
    ],
)
def test_cumulative_counts_replace_only_reported_fields(final, expected):
    start = {
        "input_tokens": 10,
        "output_tokens": 1,
        "cache_read_input_tokens": 5,
        "cache_creation_input_tokens": 2,
    }
    assert read_counts(start, final) == expected


def test_rewinding_fallback_stream_keeps_free_hold_and_actual_channel(
    wallet, upstream, monkeypatch
):
    source, target, backup = setup_routes(
        wallet, free=True, native=True, anthropic_key=str(uuid4())
    )
    lookups = fail_first_dns(monkeypatch)
    ref = "cumulative-synthetic"
    upstream[2].update(request_id=ref, anthropic_final_usage={"cache_read_input_tokens": 0})
    terminal = events(send(wallet, "rewind", model_id="auto"))[-1]
    receipt = terminal["receipt"]
    assert terminal["type"] == "error" and terminal["discard_provisional"]
    assert receipt["reason"] == "usage_unverified" and receipt["debited_units"] == 0
    assert receipt["model_id"] == backup and receipt["fallback_used"]
    assert events(send(wallet, "rewind", model_id="auto"))[-1]["receipt"] == receipt
    assert len(lookups) == 2 and len(upstream[0]) == 1
    run_id = receipt["run_id"]
    assert report(wallet, run_id)["provider_request_id"] == ref
    assert data(statement(wallet, source, ref))["status"] == "unmatched"
    assert data(statement(wallet, target, ref, amount=0))["free_run_id"] == run_id
    assert report(wallet, run_id)["provider_usage_quality"] == "unknown"
    with wallet[6]() as db:
        hold = db.get(AIFreeReservation, run_id)
        assert hold.connection_id == target and hold.actual_tokens is None
        assert db.get(AIMessage, terminal["message_id"]).content == ""
