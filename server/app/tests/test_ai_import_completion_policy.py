"""Confirmation and preview share the stored assistant completion policy."""

from sqlalchemy import func, select

from app.models import AITaskImport, LearningOperation, LearningRecord
from app.tests.ai_history_fixtures import historical_reply, history_owner


def test_non_success_confirmation_has_no_learning_effect(client, history_owner):
    # Existing, own non-complete history; never create/dispatch an upstream request.
    for state in ("waiting_first_token", "streaming", "failed", "canceled", "interrupted"):
        cid, mid = historical_reply(
            client, history_owner, "正在整理学习计划。", trace={"state": state, "run_id": "a" * 32}
        )
        result = client.post(
            f"/api/v1/ai/messages/{mid}/import-tasks",
            headers=history_owner,
            json={"confirmed": True},
        )
        assert result.status_code == 400 and result.json()["code"] == 40001
        assert "回答成功完成后" in result.json()["message"]
        preview = client.get(f"/api/v1/ai/conversations/{cid}", headers=history_owner)
        assert preview.json()["data"]["messages"][-1]["suggested_tasks"] == []
    with client.app.state.session_factory() as db:
        assert all(
            db.scalar(select(func.count()).select_from(model)) == 0
            for model in (AITaskImport, LearningOperation, LearningRecord)
        )
