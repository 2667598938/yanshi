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
