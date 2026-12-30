"""Only unambiguous response headers may identify a supplier statement."""

import pytest
from test_ai_isolated_wallet import (
    enable_free_ai,
    enable_native,
    events,
    send,
    wallet,
    wallet_database,
)
from test_ai_platform_gateway import ADMIN, connection, data, enable_probes, platform, upstream
from test_ai_supplier_budget import budgets, usage
from test_ai_wallet_statements import report, statement

CONFLICT = [("Request-ID", "case-A"), ("X-Request-Id", "case-a")]


@pytest.mark.parametrize("native", [False, True])
def test_conflicting_references_cannot_release_a_supplier_hold(wallet, upstream, native):
    if native:
        channel, _ = enable_free_ai(wallet, token_limit=5000, budget_minor=4)
        enable_native(wallet)
    else:
        channel = budgets(wallet, daily=4)
    upstream[2]["reference_headers"] = CONFLICT
    terminal = events(send(wallet, "one"))[-1]
    assert terminal["type"] == "done"
    receipt = terminal["receipt"]
    assert receipt["debited_units"] == (0 if native else 13)
    for index, (_, reference) in enumerate(CONFLICT):
        item = data(statement(wallet, channel, reference, str(index), amount=0))
        assert item["status"] == "unmatched"
    view = report(wallet, receipt["run_id"])
    assert view["provider_request_id"] is None and view["supplier_cost_minor"] is None
    if not native:
        assert usage(wallet)["held_minor"] == 4
    assert events(send(wallet, "one"))[-1]["receipt"] == receipt
    assert send(wallet, "second").status_code == 429
    assert len(upstream[0]) == 1


@pytest.mark.parametrize("capability", ["text", "stream_text"])
def test_error_responses_do_not_publish_conflicting_ids(platform, upstream, capability):
    client, admin, *_ = platform
    cfg = connection(client, admin)
    path = f"{ADMIN}/connections/{cfg['id']}"
    model = data(client.post(path + "/discover", headers=admin))["items"][0]
    enable_probes(client, admin, model["id"], [capability])
    upstream[0].clear()
    upstream[2].update(http_failure=(503, "fixture"), reference_headers=CONFLICT)
    probe = f"{ADMIN}/models/{model['id']}/probe"
    result = data(client.post(probe, headers=admin, json={"capability": capability}))
    assert result["error"] == "upstream_unavailable" and len(upstream[0]) == 1
    assert result["provider_request_id"] is None and result["cost_minor"] is None


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ([("X-Request-ID", "only-x")], "only-x"),
        ([("Request-ID", "same"), ("x-request-id", "same")], "same"),
        ([("request-id", "one"), ("Request-ID", "two")], None),
        ([("X-Request-ID", "not valid"), ("request-id", "one")], None),
        ([], None),
    ],
)
def test_only_one_exact_reference_is_usable(wallet, upstream, headers, expected):
    budgets(wallet)
    upstream[2]["reference_headers"] = headers
    receipt = events(send(wallet, "one"))[-1]["receipt"]
    assert report(wallet, receipt["run_id"])["provider_request_id"] == expected
