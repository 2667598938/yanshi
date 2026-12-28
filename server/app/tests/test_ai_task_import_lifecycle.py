"""A25 只允许完整回复写入任务，旧回执在会话删除后仍独立有效。"""

import json

from sqlalchemy import select

from app.models import AITaskImport, LearningOperation, LearningRecord
from app.tests.ai_history_fixtures import historical_reply
from app.tests.ai_history_fixtures import history_owner as history_owner


def confirm(client, headers, mid, action="import"):
    return client.post(
        f"/api/v1/ai/messages/{mid}/{action}-tasks", headers=headers, json={"confirmed": True}
    )


def test_only_completed_replies_can_import(client, history_owner):
    tasks = [{"title": "验收-未完成的计划"}]
    content = json.dumps({"tasks": tasks})
    for trace in (
        {"state": "streaming", "run_id": "partial"},
        {"state": "waiting_first_token", "run_id": "waiting"},
        {"state": "truncated"},
        {"aborted": True},
        {"failed": True},
        {"truncated": True, "draft_tasks": tasks},
    ):
        cid, mid = historical_reply(client, history_owner, content, trace=trace)
        response = confirm(client, history_owner, mid)
        assert response.status_code == 400, (trace, response.text)
        history = client.get(f"/api/v1/ai/conversations/{cid}", headers=history_owner)
        message = history.json()["data"]["messages"][-1]
        assert message["content"] == content
        assert message["suggested_tasks"] == message["draft_tasks"] == []
        assert message["task_import"]["state"] == "not_imported"
    with client.app.state.session_factory() as db:
        assert db.scalar(select(AITaskImport)) is None
        assert db.scalar(select(LearningRecord)) is None
        assert db.scalar(select(LearningOperation)) is None


def test_new_plan_after_conversation_deletion_has_its_own_receipt(client, history_owner):
    def plan(title):
        return historical_reply(client, history_owner, json.dumps({"tasks": [{"title": title}]}))

    cid, old_mid = plan("验收-旧计划")
    old = confirm(client, history_owner, old_mid).json()["data"]
    assert (
        client.delete(f"/api/v1/ai/conversations/{cid}", headers=history_owner).status_code == 200
    )
    new_cid, new_mid = plan("验收-新计划")
    history = client.get(f"/api/v1/ai/conversations/{new_cid}", headers=history_owner)
    assert history.json()["data"]["messages"][-1]["task_import"]["state"] == "not_imported"
    new = confirm(client, history_owner, new_mid).json()["data"]
    assert new["task_ids"] != old["task_ids"]
    assert confirm(client, history_owner, new_mid).json()["data"] == new
    undo = confirm(client, history_owner, old_mid, "undo").json()["data"]
    assert undo["undo"] == {"deleted": 1, "kept": []}
    assert confirm(client, history_owner, new_mid).json()["data"] == new
    records = client.get("/api/v1/sync/records", headers=history_owner).json()["data"]["records"]
    assert [(r["id"], r["record"]["title"]) for r in records if r["record"] is not None] == [
        (new["task_ids"][0], "验收-新计划")
    ]


def test_unrelated_sync_operation_is_not_a_legacy_plan(client, history_owner):
    cid, mid = historical_reply(client, history_owner, '{"tasks":[{"title":"计划"}]}')
    manual = {"type": "task", "id": "unrelated", "title": "手工任务"}
    result = client.post(
        "/api/v1/sync/commands",
        headers=history_owner,
        json={
            "operationId": f"ai-task-import-{mid}",
            "changes": [{"id": manual["id"], "record": manual, "expectedRevision": 0}],
        },
    )
    assert result.status_code == 200, result.text
    assert confirm(client, history_owner, mid, "undo").status_code == 404
    history = client.get(f"/api/v1/ai/conversations/{cid}", headers=history_owner)
    assert history.json()["data"]["messages"][-1]["task_import"]["state"] == "not_imported"
    assert confirm(client, history_owner, mid).json()["data"]["task_ids"] == [f"ai-task-{mid}-0"]
    assert confirm(client, history_owner, mid, "undo").json()["data"]["undo"]["deleted"] == 1
    with client.app.state.session_factory() as db:
        assert not db.scalar(
            select(LearningRecord).where(LearningRecord.id == manual["id"])
        ).deleted


def test_history_revalidates_draft_batch_size(client, history_owner):
    for size in (31, 30):
        tasks = [{"title": f"计划 {i}"} for i in range(size)]
        cid, mid = historical_reply(client, history_owner, "计划", trace={"draft_tasks": tasks})
        reply = client.get(f"/api/v1/ai/conversations/{cid}", headers=history_owner)
        message = reply.json()["data"]["messages"][-1]
        if size == 31:
            assert not message["draft_tasks"]
            assert confirm(client, history_owner, mid).status_code == 400
        else:
            assert len(message["draft_tasks"]) == 30
            assert confirm(client, history_owner, mid).json()["data"]["imported_count"] == 30


def test_legacy_plan_survives_deleted_chat_and_replays_undo(client, history_owner):
    cid, mid = historical_reply(client, history_owner, '{"tasks":[{"title":"计划"}]}')
    assert client.delete(f"/api/v1/ai/conversations/{cid}", headers=history_owner).is_success
    rid = f"ai-task-{mid}-0"
    task = {"type": "task", "title": "旧计划", "id": rid, "source": "ai", "source_message_id": mid}
    response = client.post(
        "/api/v1/sync/commands",
        headers=history_owner,
        json={
            "operationId": f"ai-task-import-{mid}",
            "changes": [{"id": rid, "expectedRevision": 0, "record": task}],
        },
    )
    assert response.status_code == 200
    undo = confirm(client, history_owner, mid, "undo").json()["data"]
    assert undo["undo"] == {"deleted": 1, "kept": []}
    assert confirm(client, history_owner, mid, "undo").json()["data"] == undo
