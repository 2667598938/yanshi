"""T77/T78/T85/T86: two independent logins import and undo synthetic tasks.

Run from server: python -m pytest -q ../tools/acceptance_task_import.py
"""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from uuid import uuid4

import pytest
from app.models import LearningRecord
from app.tests.ai_history_fixtures import historical_reply
from app.tests.conftest import login
from app.tests.test_beta_end_to_end import actors, h
from fastapi.testclient import TestClient

pytest_plugins = ["app.tests.conftest"]


def data(response):
    assert response.status_code == 200
    return response.json()["data"]


@pytest.mark.parametrize("order", ["edit-first", "undo-first", "concurrent"])
def test_two_sessions_preserve_committed_edits_on_undo(client, order):
    config = client.app.state.settings
    assert config.environment == "test" and not config.commerce_online_enabled
    other, owner, uid = actors(client)
    data(client.put("/api/v1/users/me", headers=owner, json={"is_private_mode": True}))
    tasks = [
        {"title": f"演练{i}", "estimated_min": 30, "accept_criteria": "完成练习"}
        for i in range(5)
    ]
    reply = "```yanshi_tasks\n" + json.dumps({"tasks": tasks}) + "\n```"
    cid, mid = historical_reply(client, owner, reply)
    conversation = f"/api/v1/ai/conversations/{cid}"
    start = f"/api/v1/ai/messages/{mid}/import-tasks"
    undo = f"/api/v1/ai/messages/{mid}/undo-tasks"
    selection = {"confirmed": True, "selected": [0, 1, 2, 3]}
    ids = [f"ai-task-{mid}-{i}" for i in range(5)]
    assert client.get(conversation, headers=other).status_code == 404
    assert client.post(start, headers=other, json=selection).status_code == 404
    assert (
        client.post(start, headers=owner, json={"confirmed": False}).status_code == 400
    )
    with client.app.state.session_factory() as db:
        assert all(db.get(LearningRecord, (uid, key)) is None for key in ids)

    receipt = data(client.post(start, headers=owner, json=selection))
    assert receipt["task_ids"] == ids[:4]
    assert client.post(undo, headers=other, json={"confirmed": True}).status_code == 404
    with closing(TestClient(client.app)) as second:
        peer = h(login(second, "beta-owner@test.com", "Friend2028")["access_token"])
        assert data(second.post(start, headers=peer, json=selection)) == receipt
        rows = data(second.get("/api/v1/sync/records", headers=peer))["records"]
        imported = {row["id"]: row for row in rows if row["id"] in ids}
        assert set(imported) == set(ids[:4])
        assert all(
            row["record"]["source_message_id"] == mid for row in imported.values()
        )

        def edit(index, **fields):
            row = imported[ids[index]]
            change = {
                "id": row["id"],
                "expectedRevision": row["revision"],
                "record": {**row["record"], **fields},
            }
            return second.post(
                "/api/v1/sync/commands",
                headers=peer,
                json={"operationId": str(uuid4()), "changes": [change]},
            )

        def revert():
            return data(client.post(undo, headers=owner, json={"confirmed": True}))

        data(edit(0, title="保留手改"))
        data(edit(1, done=1))
        if order == "concurrent":
            barrier = Barrier(2, timeout=15)

            def race():
                barrier.wait()
                return edit(2, title="另一设备")

            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(race)
                barrier.wait()
                result = revert()
                response = future.result(timeout=30)
        elif order == "edit-first":
            response = edit(2, title="另一设备")
            result = revert()
            assert response.status_code == 200
        else:
            result = revert()
            response = edit(2, title="另一设备")
            assert response.status_code == 409

        if response.status_code != 200:
            assert response.status_code == 409 and response.json()["code"] == 40902
        saved = response.status_code == 200
        expected = {ids[0]: "已修改", ids[1]: "已完成"}
        if saved:
            expected[ids[2]] = "已修改"
        assert result["undo"]["deleted"] == 4 - len(expected)
        kept = result["undo"]["kept"]
        assert len(kept) == len(expected)
        assert {v["id"]: v["reason"] for v in kept} == expected
        assert revert() == result
        assert data(second.post(start, headers=peer, json=selection)) == result
        history = data(second.get(conversation, headers=peer))
        assert history["messages"][-1]["task_import"]["state"] == "undone"

    with client.app.state.session_factory() as db:
        rows = [db.get(LearningRecord, (uid, key)) for key in ids]
        assert rows[4] is None
        assert [r.deleted for r in rows[:4]] == [0, 0, int(not saved), 1]
        assert json.loads(rows[0].body)["title"] == "保留手改"
        assert json.loads(rows[1].body)["done"] == 1
        if saved:
            assert json.loads(rows[2].body)["title"] == "另一设备"
