"""P3-c 学习总结工具化：今日总结专用路径、复盘优先走工具、数据不足不编造。

- learning_summary 扩展今日子对象（专注/科目分布/任务完成/错题到期），
  today_summary 一次调用返回该子对象；两者都只读本人已同步记录。
- 复盘（review）+ 工具开启时跳过提示词摘要注入，先调 today_summary；
  工具未开时回落现有摘要路线；模型未调工具就直接作答时强制先调工具。
- 全部用 mock 模型（ai_agent.model_step），不打真实网络，不用真实模型 Key。"""

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.config import Settings
from app.models import LearningRecord, User
from app.schemas import session as session_schema
from app.services import ai_agent, ai_context, ai_usage
from app.services.session_records import refresh_facts
from app.tests.conftest import login
from app.tests.test_ai import authorize_test_model, fake_ark, friend
from app.tests.test_ai_tools_p3a import fake_model_step, tool_call

CN = timezone(timedelta(hours=8))
STUDY_NOW = datetime(2026, 11, 30, 12, tzinfo=CN)


@pytest.fixture(autouse=True)
def fixed_study_clock(monkeypatch):
    now_utc = STUDY_NOW.astimezone(UTC).replace(tzinfo=None)
    for module in (ai_agent, ai_context, ai_usage, session_schema):
        monkeypatch.setattr(module, "utcnow", lambda: now_utc)


def beijing_today():
    return STUDY_NOW.date()


def now_ms():
    return int(STUDY_NOW.timestamp() * 1000)


def friend_id(client):
    with client.app.state.session_factory() as db:
        return db.scalar(select(User.id).where(User.email == "ai1@test.com"))


def seed_today(client, uid):
    """今日：专注 math 1800s + english 900s；昨日另有 600s（应排除在今日外）。
    任务：今日到期 3 项（完成 2 / 待办 1），另有明日到期、逾期未做、昨日完成各 1 项。
    错题：到期 2 道（含 1 道旧版日期字符串）、未到期 1 道、已掌握 1 道、
    今日已复习 1 道（未到期）。"""
    today = beijing_today()
    yesterday = today - timedelta(days=1)
    now = now_ms()
    rows = [
        {
            "id": "s-math",
            "type": "session",
            "mode": "timer",
            "status": "done",
            "actualSec": 1800,
            "plannedMin": 30,
            "subjectId": "math",
            "date": today.isoformat(),
            "startedAt": now - 3600_000,
            "endedAt": now - 1800_000,
        },
        {
            "id": "s-en",
            "type": "session",
            "mode": "timer",
            "status": "done",
            "actualSec": 900,
            "plannedMin": 15,
            "subjectId": "english",
            "date": today.isoformat(),
            "startedAt": now - 1800_000,
            "endedAt": now - 900_000,
        },
        {
            "id": "s-old",
            "type": "session",
            "mode": "timer",
            "status": "done",
            "actualSec": 600,
            "plannedMin": 10,
            "subjectId": "math",
            "date": yesterday.isoformat(),
            "startedAt": now - 90000_000,
            "endedAt": now - 89400_000,
        },
        {
            "id": "t-done1",
            "type": "task",
            "title": "背单词",
            "dueDate": today.isoformat(),
            "done": 1,
            "doneAt": now - 7200_000,
            "estimatedMin": 30,
            "acceptCriteria": "",
        },
        {
            "id": "t-done2",
            "type": "task",
            "title": "做数学",
            "dueDate": today.isoformat(),
            "done": 1,
            "doneAt": now - 3600_000,
            "estimatedMin": 45,
            "acceptCriteria": "",
        },
        {
            "id": "t-todo",
            "type": "task",
            "title": "读英语",
            "dueDate": today.isoformat(),
            "done": 0,
            "doneAt": 0,
            "estimatedMin": 20,
            "acceptCriteria": "",
        },
        {
            "id": "t-tomorrow",
            "type": "task",
            "title": "明日任务",
            "dueDate": (today + timedelta(days=1)).isoformat(),
            "done": 0,
            "doneAt": 0,
            "estimatedMin": 20,
            "acceptCriteria": "",
        },
        {
            "id": "t-overdue",
            "type": "task",
            "title": "逾期任务",
            "dueDate": yesterday.isoformat(),
            "done": 0,
            "doneAt": 0,
            "estimatedMin": 20,
            "acceptCriteria": "",
        },
        {
            "id": "t-done-yesterday",
            "type": "task",
            "title": "昨日完成",
            "dueDate": yesterday.isoformat(),
            "done": 1,
            "doneAt": now - 90000_000,
            "estimatedMin": 20,
            "acceptCriteria": "",
        },
        {
            "id": "m-due",
            "type": "mistake",
            "subjectId": "math",
            "chapter": "极限",
            "reason": "other",
            "content": "错题1",
            "mastered": 0,
            "stage": 0,
            "nextReviewAt": now - 1000,
            "history": [],
            "sourceDate": today.isoformat(),
        },
        {
            "id": "m-not-due",
            "type": "mistake",
            "subjectId": "english",
            "chapter": "单词",
            "reason": "other",
            "content": "错题2",
            "mastered": 0,
            "stage": 1,
            "nextReviewAt": now + 3600_000,
            "history": [],
            "sourceDate": today.isoformat(),
        },
        {
            "id": "m-mastered",
            "type": "mistake",
            "subjectId": "math",
            "chapter": "积分",
            "reason": "other",
            "content": "错题3",
            "mastered": 1,
            "stage": 8,
            "nextReviewAt": None,
            "history": [],
            "sourceDate": today.isoformat(),
        },
        {
            "id": "m-reviewed",
            "type": "mistake",
            "subjectId": "politics",
            "chapter": "马原",
            "reason": "other",
            "content": "错题4",
            "mastered": 0,
            "stage": 1,
            "nextReviewAt": now + 7200_000,
            "history": [
                {
                    "date": today.isoformat(),
                    "remembered": True,
                    "at": now - 1000,
                    "fromStage": 0,
                    "intervalMinutes": 5,
                }
            ],
            "sourceDate": today.isoformat(),
        },
        {
            "id": "m-legacy-date",
            "type": "mistake",
            "subjectId": "math",
            "chapter": "线代",
            "reason": "other",
            "content": "错题5",
            "mastered": 0,
            "stage": 0,
            "nextReviewAt": "2026-01-01",
            "history": [],
            "sourceDate": today.isoformat(),
        },
    ]
    with client.app.state.session_factory() as db:
        for row in rows:
            db.add(LearningRecord(user_id=uid, id=row["id"], body=json.dumps(row)))
        db.commit()


def today_summary_via_tool(client, uid):
    settings = Settings(_env_file=None)
    with client.app.state.session_factory() as db:
        return asyncio.run(ai_agent.execute_tool("today_summary", {}, db, settings, uid, False))


def chat_with_tools(client, friend, monkeypatch, calls, final, scene="review"):
    authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    client.app.state.settings.brave_search_api_key = ""
    captured = fake_model_step(monkeypatch, calls, final=final)
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    result = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={
            "content": "总结我今天学了什么",
            "conversation_id": cid,
            "scene": scene,
            "use_tools": True,
            "use_learning_records": True,
        },
    )
    assert result.status_code == 200, result.text
    return cid, result.json()["data"], captured


def test_today_summary_returns_complete_today_breakdown(client, friend):
    uid = friend_id(client)
    seed_today(client, uid)
    result = today_summary_via_tool(client, uid)
    assert result["date"] == beijing_today().isoformat()
    assert result["focus_seconds"] == 2700
    assert result["sessions"] == 2
    assert result["subject_seconds"] == {"math": 1800, "english": 900}
    assert result["tasks"] == {"total": 3, "completed": 2, "pending": 1}
    assert result["tasks_completed_today"] == 2
    assert result["mistakes"] == {"due": 2, "reviewed_today": 1, "unmastered": 4}
    assert result["source"] == "本人已同步记录"


def test_learning_summary_reuses_same_today_breakdown(client, friend):
    uid = friend_id(client)
    seed_today(client, uid)
    with client.app.state.session_factory() as db:
        result = ai_agent.learning_summary(db, uid, 7)
    # 旧字段原样保留；窗口统计含昨日，今日子对象只含今日
    assert result["focus_seconds"] == 3300
    assert result["sessions"] == 3
    assert result["from"] <= beijing_today().isoformat() <= result["through"]
    assert result["today"]["focus_seconds"] == 2700
    assert result["today"]["subject_seconds"] == {"math": 1800, "english": 900}
    assert result["today"]["tasks"] == {"total": 3, "completed": 2, "pending": 1}
    assert result["today"]["mistakes"] == {"due": 2, "reviewed_today": 1, "unmastered": 4}


def test_summaries_exclude_conflicted_and_invalid_sessions(client, friend):
    uid = friend_id(client)
    seed_today(client, uid)
    now = now_ms()
    session = {
        "type": "session",
        "mode": "timer",
        "status": "done",
        "plannedMin": 15,
        "subjectId": "politics",
        "actualSec": 900,
        "date": beijing_today().isoformat(),
    }
    extra = [
        {**session, "id": "overlap-a", "startedAt": now - 900_000, "endedAt": now},
        {**session, "id": "overlap-b", "startedAt": now - 600_000, "endedAt": now},
        {**session, "id": "invalid-legacy"},
    ]

    with client.app.state.session_factory() as db:
        db.add_all(LearningRecord(user_id=uid, id=row["id"], body=json.dumps(row)) for row in extra)
        refresh_facts(db, uid)
        db.commit()
        account = ai_context.account_context(db, uid)
        week = ai_agent.learning_summary(db, uid, 7)

    today = today_summary_via_tool(client, uid)
    assert account["session_issues"]["excluded"] == 3
    assert today["focus_seconds"] == account["today_focus_seconds"] == 2700
    assert today["subject_seconds"] == {"math": 1800, "english": 900}
    assert today["sessions"] == 2
    assert week["focus_seconds"] == 3300
    assert week["sessions"] == 3


def test_today_summary_counts_the_review_that_mastered_a_mistake(client, friend):
    uid = friend_id(client)
    row = {
        "id": "m-mastered-today",
        "type": "mistake",
        "mastered": 1,
        "nextReviewAt": None,
        "history": [{"date": beijing_today().isoformat(), "at": now_ms() - 1000}],
    }
    with client.app.state.session_factory() as db:
        db.add(LearningRecord(user_id=uid, id=row["id"], body=json.dumps(row)))
        db.commit()

    assert today_summary_via_tool(client, uid)["mistakes"] == {
        "due": 0,
        "reviewed_today": 1,
        "unmastered": 0,
    }


def test_today_summary_empty_day_reports_zeros(client, friend):
    uid = friend_id(client)
    result = today_summary_via_tool(client, uid)
    assert result == {
        "date": beijing_today().isoformat(),
        "focus_seconds": 0,
        "sessions": 0,
        "subject_seconds": {},
        "tasks": {"total": 0, "completed": 0, "pending": 0},
        "tasks_completed_today": 0,
        "mistakes": {"due": 0, "reviewed_today": 0, "unmastered": 0},
        "source": "本人已同步记录",
    }


def test_today_summary_rejects_extra_args(client, friend):
    uid = friend_id(client)
    settings = Settings(_env_file=None)
    with client.app.state.session_factory() as db, pytest.raises(ValidationError):
        asyncio.run(ai_agent.execute_tool("today_summary", {"days": 7}, db, settings, uid, False))


def test_review_with_tools_calls_today_summary_not_prompt_summary(client, friend, monkeypatch):
    uid = friend_id(client)
    seed_today(client, uid)
    cid, data, captured = chat_with_tools(
        client,
        friend,
        monkeypatch,
        [[tool_call("c1", "today_summary", {})]],
        final="今天专注2700秒，数学1800秒、英语900秒，任务完成2/3，错题到期2道、已复习1道。",
    )
    assert data["reply"].startswith("今天专注2700秒")
    assert [t["name"] for t in data["tools"]] == ["today_summary"]
    assert all(t["status"] == "done" for t in data["tools"])
    # 首轮发给模型的各条消息里没有提示词摘要注入（避免预算截断丢数据）
    first_messages = captured[0]["messages"]
    assert not any("本人账号数据摘要" in (m.get("content") or "") for m in first_messages)
    # 复盘指令在，工具结果真的进了下一轮
    assert any("today_summary" in (m.get("content") or "") for m in first_messages)
    tool_messages = [m for m in captured[1]["messages"] if m.get("role") == "tool"]
    assert len(tool_messages) == 1
    assert json.loads(tool_messages[0]["content"])["focus_seconds"] == 2700
    assert json.loads(tool_messages[0]["content"])["tasks"] == {
        "total": 3,
        "completed": 2,
        "pending": 1,
    }
    # tool_trace 落库
    messages = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"][
        "messages"
    ]
    assert [t["name"] for t in messages[-1]["tools"]] == ["today_summary"]


def test_review_empty_day_tool_result_fed_to_model_and_no_invented_numbers(
    client, friend, monkeypatch
):
    _cid, data, captured = chat_with_tools(
        client,
        friend,
        monkeypatch,
        [[tool_call("c1", "today_summary", {})]],
        final="今天没有专注记录，也没有到期错题；数据不足，无法总结时长。",
    )
    assert data["reply"] == "本次读取的今日已同步汇总没有可复盘的数据；这不代表你没有学习。"
    tool_messages = [m for m in captured[1]["messages"] if m.get("role") == "tool"]
    assert json.loads(tool_messages[0]["content"])["focus_seconds"] == 0
    assert json.loads(tool_messages[0]["content"])["subject_seconds"] == {}
    assert json.loads(tool_messages[0]["content"])["tasks"]["total"] == 0
    # 诚实的终答里不得出现虚构的时长数字
    assert not re.search(r"\d+\s*(秒|分钟|小时)", data["reply"])


def test_review_model_answering_without_tool_is_prompted_to_call_it(client, friend, monkeypatch):
    authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    client.app.state.settings.brave_search_api_key = ""
    captured = []
    state = {"n": 0}

    async def fake(base, key, payload):
        captured.append(payload)
        n = state["n"]
        state["n"] += 1
        if n == 0:
            return (
                {"content": "今天专注了120分钟，数学学了60分钟。", "tool_calls": []},
                {"prompt_tokens": 5, "completion_tokens": 2},
            )
        if n == 1:
            return (
                {"content": None, "tool_calls": [tool_call("c1", "today_summary", {})]},
                {"prompt_tokens": 5, "completion_tokens": 2},
            )
        return (
            {"content": "今天没有专注记录，无法总结时长。", "tool_calls": []},
            {"prompt_tokens": 5, "completion_tokens": 3},
        )

    monkeypatch.setattr("app.services.ai_agent.model_step", fake)
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    result = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={
            "content": "总结我今天学了什么",
            "conversation_id": cid,
            "scene": "review",
            "use_tools": True,
            "use_learning_records": True,
        },
    )
    assert result.status_code == 200, result.text
    data = result.json()["data"]
    # 编造的 120 分钟回答绝不能成为终答
    assert data["reply"] == "本次读取的今日已同步汇总没有可复盘的数据；这不代表你没有学习。"
    assert "120" not in data["reply"]
    assert [t["name"] for t in data["tools"]] == ["today_summary"]
    # 编造文本也没有留在后续轮次的对话里
    assert "120分钟" not in json.dumps(captured[1]["messages"], ensure_ascii=False)
    assert "120分钟" not in json.dumps(captured[2]["messages"], ensure_ascii=False)


def test_review_without_tools_falls_back_to_prompt_summary(client, friend, fake_ark, monkeypatch):
    authorize_test_model(monkeypatch)
    uid = friend_id(client)
    seed_today(client, uid)
    result = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={"content": "总结我今天学了什么", "scene": "review", "use_learning_records": True},
    )
    assert result.status_code == 200, result.text
    injected = [
        m
        for m in fake_ark["messages"]
        if m.get("role") == "user" and "本人账号数据摘要" in m.get("content", "")
    ]
    assert len(injected) == 1
    summary = json.loads(injected[0]["content"].split("本人账号数据摘要", 1)[1].split("：", 1)[1])
    assert summary["today_focus_seconds"] == 2700
    assert summary["task_counts"]["today_completed"] == 2


def test_review_stream_done_event_carries_today_summary_trace(client, friend, monkeypatch):
    uid = friend_id(client)
    seed_today(client, uid)
    authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    fake_model_step(monkeypatch, [[tool_call("c1", "today_summary", {})]], final="今天专注2700秒。")
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    with client.stream(
        "POST",
        "/api/v1/ai/chat/stream",
        headers=friend,
        json={
            "content": "总结我今天学了什么",
            "conversation_id": cid,
            "scene": "review",
            "use_tools": True,
            "use_learning_records": True,
        },
    ) as r:
        assert r.status_code == 200, r.text
        body = "".join(r.iter_text())
    events = [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]
    done = events[-1]
    assert done["type"] == "done"
    assert done["reply"] == "今天专注2700秒。"
    assert [t["name"] for t in done["tools"]] == ["today_summary"]
    messages = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"][
        "messages"
    ]
    assert [t["name"] for t in messages[-1]["tools"]] == ["today_summary"]


def test_today_summary_invalid_args_recorded_as_failed_tool_call(client, friend, monkeypatch):
    _cid, data, _ = chat_with_tools(
        client,
        friend,
        monkeypatch,
        [[tool_call("c1", "today_summary", {"days": 7})]],
        final="参数不对，请重试。",
    )
    assert data["tools"] == [
        {"name": "today_summary", "arguments": {"days": 7}, "status": "failed"}
    ]
    assert data["reply"] == "未取得可用的今日学习汇总，无法确认你的学习时长或完成情况。"


@pytest.mark.parametrize("kind", ["omitted", "invalid", "empty", "incompatible", "unavailable"])
def test_review_does_not_publish_ungrounded_model_text(client, friend, monkeypatch, kind):
    invented = "这一天学习了七小时。"
    calls = [] if kind == "omitted" else [[tool_call(
        "c1", "today_summary", {"days": 7} if kind == "invalid" else {}
    )]]
    if kind == "incompatible":
        monkeypatch.setattr(ai_agent, "today_summary", lambda *_: {"wrong_schema": True})
    if kind == "unavailable":
        def unavailable(*_):
            raise ai_agent.ApiError(503, 50301, "无法取得汇总")
        monkeypatch.setattr(ai_agent, "today_summary", unavailable)
    cid, data, steps = chat_with_tools(client, friend, monkeypatch, calls, final=invented)
    expected = (
        "本次读取的今日已同步汇总没有可复盘的数据；这不代表你没有学习。"
        if kind == "empty" else "未取得可用的今日学习汇总，无法确认你的学习时长或完成情况。"
    )
    assert data["reply"] == expected
    assert len(steps) == (3 if kind == "omitted" else 2)
    history = client.get(f"/api/v1/ai/conversations/{cid}", headers=friend).json()["data"]
    assert invented not in json.dumps(history, ensure_ascii=False)
    assert expected in json.dumps(history, ensure_ascii=False)


def test_general_with_learning_tools_does_not_require_review(client, friend, monkeypatch):
    _, data, steps = chat_with_tools(client, friend, monkeypatch, [], "写一个学习故事。", scene="general")
    assert data["reply"] == "写一个学习故事。"
    assert len(steps) == 1


def test_review_tool_timeout_remains_explicit_failure(client, friend, monkeypatch):
    authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True

    async def timeout(*args):
        raise TimeoutError

    monkeypatch.setattr(ai_agent, "execute_tool", timeout)
    steps = fake_model_step(monkeypatch, [[tool_call("c1", "today_summary", {})]])
    result = client.post(
        "/api/v1/ai/chat", headers=friend,
        json={"content": "复盘", "scene": "review", "use_tools": True, "use_learning_records": True},
    )
    assert result.status_code == 504
    assert "工具模式处理超时" in result.text
    assert len(steps) == 1
