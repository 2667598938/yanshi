"""Synthetic account isolation and aggregate checks for T62. Uses the test-only model fixture."""

import json

from app.tests.test_ai import authorize_test_model
from app.tests.test_ai_tools_p3c import (
    beijing_today,
    friend_id,
    seed_today,
)
from app.tests.test_group_v1 import push
from app.tests.test_notices import h, login, member

pytest_plugins = [
    "app.tests.conftest",
    "app.tests.test_ai",
    "app.tests.test_ai_tools_p3c",
]


def test_t62(client, friend, fake_ark, monkeypatch):
    authorize_test_model(monkeypatch)
    uid = friend_id(client)
    seed_today(client, uid)
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    stranger = member(client, admin, "other@example.test")
    push(
        client,
        h(stranger["access_token"]),
        [
            {
                "id": "isolated",
                "type": "task",
                "title": "不可混入的第二账号记录",
                "dueDate": beijing_today().isoformat(),
                "estimatedMin": 91,
            }
        ],
    )
    client.app.state.settings.ai_context_budget = 6000
    res = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={
            "content": "复盘我今天学习",
            "scene": "review",
            "use_learning_records": True,
        },
    )
    assert res.status_code == 200
    msgs = [
        x["content"]
        for x in fake_ark["messages"]
        if x["role"] == "user" and "本人账号数据摘要" in x["content"]
    ]
    assert len(msgs) == 1
    raw = msgs[0].split("本人账号数据摘要", 1)[1].split("：", 1)[1]
    data = json.loads(raw)
    assert len(raw.encode()) <= 6000
    assert data["today_focus_seconds"] == 2700 and data["heatmap"] == {
        "days": 30,
        "active_days": 2,
        "seconds": 3300,
    }
    assert data["task_counts"]["today_completed"] == 2 and data["tasks"]["pending"]
    assert any(
        task["min"] == 30 and task["title"] == "背单词"
        for task in data["tasks"]["completed"]
    )
    assert data["self_status"]
    assert "不可混入的第二账号记录" not in raw and "other@example.test" not in raw
    assert not any(
        k in raw.lower()
        for k in ["password", "api_key", "authorization", "access_token"]
    )
