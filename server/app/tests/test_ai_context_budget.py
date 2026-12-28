"""F-48 摘要：今日优先、逾期先于未来、预算与省略标记可见。"""

from datetime import timedelta

from app.modules.ai.services.ai_context import account_context
from app.tests.test_ai import friend
from app.tests.test_current_workflows import me
from app.tests.test_group_v1 import push
from app.time import utcnow


def test_summary_priority_budget_and_omission_flags(client, friend):
    today = (utcnow() + timedelta(hours=8)).date()
    records = [
        {
            "id": "future",
            "type": "task",
            "title": "未来任务",
            "dueDate": (today + timedelta(days=2)).isoformat(),
        },
        {
            "id": "overdue-b",
            "type": "task",
            "title": "逾期后",
            "dueDate": (today - timedelta(days=1)).isoformat(),
        },
        {
            "id": "overdue-a",
            "type": "task",
            "title": "逾期先",
            "dueDate": (today - timedelta(days=3)).isoformat(),
        },
        {"id": "today", "type": "task", "title": "今日任务", "dueDate": today.isoformat()},
    ]
    push(client, friend, records)
    with client.app.state.session_factory() as db:
        result = account_context(db, me(client, friend), 1200)
    pending = result["tasks"]["pending"]
    assert pending[0]["title"] == "今日任务"
    assert [item["title"] for item in pending[1:3]] == ["逾期先", "逾期后"]
    assert pending[3]["title"] == "未来任务"
    assert result["budget"]["mode"] == "utf8_bytes_conservative"
    assert result["limits"] == {"pending": 20, "completed": 6}
    assert isinstance(result["omitted"], list)
