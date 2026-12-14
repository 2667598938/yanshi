import json
import os
from pathlib import Path

import pytest
from test_ai_isolated_wallet import balance, enable_free_ai, events, send
from test_ai_isolated_wallet import wallet as wallet
from test_ai_platform_gateway import AI, data
from test_ai_platform_gateway import upstream as upstream

from app.models import AIMessage


@pytest.fixture
def wallet_database(tmp_path):
    return f"sqlite:///{tmp_path / 'scan.sqlite'}"


@pytest.mark.parametrize("good,bad", [(1, 31), (1, 32), (0, 32), (5, 27), (5, 28), (5, 29)])
def test_scan_window(wallet, upstream, good, bad):
    client, _, member, _, _, model, sessions = wallet
    enable_free_ai(wallet, token_limit=5000)
    cid = data(client.post(AI + "/conversations", headers=member, json={"title": "scan"}))["id"]
    with sessions.begin() as db:
        for i in range(good + bad):
            db.add(AIMessage(conversation_id=cid, role="user", content=f"q{i}"))
            db.add(
                AIMessage(
                    conversation_id=cid,
                    role="assistant",
                    content=f"a{i}",
                    tool_trace="{}" if i < good else '{"state":"failed"}',
                )
            )
    body = {"conversation_id": cid, "content": "next"}
    quote = data(client.post(AI + "/quotes", headers=member, json={"model_id": model, **body}))
    coverage = quote["history_coverage"]
    assert not upstream[0]

    def run():
        response = send(wallet, "scan-window", quote_id=quote["quote_id"], **body)
        return events(response)[-1]["receipt"]

    receipt = run()
    assert run() == receipt and len(upstream[0]) == 1
    assert receipt["debited_units"] == balance(wallet)["reserved"] == 0
    payload = [m["content"] for m in upstream[0][0][2]["messages"] if m["role"] != "system"]
    kept = coverage["included_turns"]
    # Keep at least the successful pairs already visible inside the original 64 rows.
    assert min(good, 4, max(0, 32 - bad)) <= kept <= min(good, 4)
    assert payload == [s for i in range(good - kept, good) for s in (f"q{i}", f"a{i}")] + ["next"]
    print(good, bad, coverage, payload)
    reason = coverage["omitted_by"]
    if folder := os.getenv("SCAN_REPORT_DIR"):
        # Export only the synthetic coverage fields, even for a failed expectation.
        report = {"included_turns": kept, "omitted_by": reason}
        with (Path(folder) / f"scan-{good}-{bad}.json").open("x", encoding="utf-8") as out:
            json.dump(report, out)
    if kept == good:
        assert reason is None, "成功历史已全部带入或为空，仍报告遗漏"
    else:
        assert isinstance(reason, str) and reason.strip(), "旧成功轮未带入，也没有遗漏提示"
