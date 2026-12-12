"""Loopback TLS only: an error reference correlates costs, never proves success."""

import pytest
from test_ai_isolated_wallet import enable_free_ai, events, send, wallet, wallet_database
from test_ai_platform_gateway import ADMIN, AI, data, upstream


@pytest.mark.parametrize("http_status", [403, 429, 503])
def test_error_reference_reconciles_without_answer_or_user_charge(wallet, upstream, http_status):
    client, admin, member, _, _, _, _ = wallet
    cid, _ = enable_free_ai(wallet)
    ref = f"safe-fixture-{http_status}"
    upstream[2].update(
        reject=True,
        reject_status=http_status,
        reject_reference=ref,
        reject_code="insufficient_user_quota",
    )
    result = events(send(wallet, "not-success"))
    assert [event["type"] for event in result] == ["status", "error"]
    receipt = result[-1]["receipt"]
    assert receipt["state"] == "failed" and receipt["debited_units"] == 0
    reason = "provider_rate_limited" if http_status == 429 else "provider_unavailable"
    assert receipt["reason"] == reason
    assert "模型服务" in result[-1]["message"] and "未扣" in result[-1]["message"]
    assert "insufficient_user_quota" not in str(result)
    assert ref not in str(result)
    path = f"{ADMIN}/wallet/reconciliation/runs/{receipt['run_id']}"
    before = data(client.get(path, headers=admin))
    assert before["provider_request_id"] == ref and before["supplier_cost_minor"] is None
    assert before["provider_usage_quality"] == "unknown"
    assert events(send(wallet, "not-success"))[-1]["receipt"] == receipt
    assert len(upstream[0]) == 1
    statement = data(
        client.post(
            f"{ADMIN}/connections/{cid}/statement-entries",
            headers=admin,
            json={
                "statement_ref": "synthetic-supplier",
                "line_ref": "failure",
                "provider_request_id": ref,
                "currency": "USD",
                "amount_minor": 1,
            },
        )
    )
    assert statement["free_run_id"] == receipt["run_id"]
    after = data(client.get(path, headers=admin))
    assert after["supplier_cost_minor"] == 1 and after["debited_units"] == 0
    assert after["state"] == "failed"
    assert data(client.get(f"{AI}/runs/{receipt['run_id']}/receipt", headers=member)) == receipt
