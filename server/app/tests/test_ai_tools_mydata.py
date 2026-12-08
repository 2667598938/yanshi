"""AI 本人数据全量只读（product-v1 第二批修正，用户 2026-11-30 20:40 定稿）。

- my_data 可读当前登录用户在系统内的全部本人数据（任务、错题、专注记录、
  科目、专业方向、自习室、动态、资料、励志投稿、考试节点、个人设置），
  不再按逐项白名单限制。
- 边界：只读本人数据；不读其他账号的私有数据，不读管理员专属数据。
  user_id 只取已认证的调用方，绝不来自工具参数；切账号后读到的必须
  是新账号的数据。
- 只读：调用前后各表行数不变。

全部用直接调用 execute_tool，不打真实网络，不用真实模型 Key。
"""

import asyncio
import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.models import (
    Comment,
    Inspiration,
    LearningRecord,
    Post,
    Resource,
    ResourceFavorite,
    Room,
    RoomMember,
    User,
)
from app.services import ai_agent
from app.tests.test_ai import ADMIN, friend, h, login  # noqa: F401
from app.tests.test_ai import authorize_test_model
from app.tests.test_ai_tools_p3a import fake_model_step, tool_call


def _uid(client, email):
    with client.app.state.session_factory() as db:
        return db.scalar(select(User.id).where(User.email == email))


def _add_member(client, email, nickname):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    response = client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": email, "nickname": nickname, "password": "Member2028"},
    )
    assert response.status_code == 200, response.text
    return _uid(client, email)


def _seed_user_data(client, uid, marker):
    """给 uid 播一份带 marker 的全分区本人数据；返回播入前的各表行数。"""
    started = int(datetime(2026, 11, 29, 2, 0, tzinfo=timezone.utc).timestamp() * 1000)
    records = [
        ("subject-1", {"type": "subject", "id": "subj-math", "name": "数学"}),
        ("prefs-1", {"type": "preferences", "value": {"majorTrack": "econ"}}),
        (
            "task-1",
            {
                "type": "task",
                "id": "task-1",
                "title": f"{marker}-背单词",
                "dueDate": "2026-12-26",
                "done": False,
                "subjectId": "subj-math",
                "acceptCriteria": "做完",
            },
        ),
        (
            "mis-1",
            {
                "type": "mistake",
                "id": "mis-1",
                "content": f"{marker}-错题内容",
                "chapter": "第三章",
                "reason": "粗心",
                "subjectId": "subj-math",
                "mastered": False,
            },
        ),
        (
            "ses-1",
            {
                "type": "session",
                "id": "ses-1",
                "subjectId": "subj-math",
                "learningContent": f"{marker}-高数",
                "note": "",
                "startedAt": started,
                "endedAt": started + 25 * 60 * 1000,
                "mode": "timer",
                "status": "done",
                "plannedMin": 25,
            },
        ),
        (
            "node-1",
            {
                "type": "timeNode",
                "id": "node-1",
                "value": {"node_name": f"{marker}-节点", "target_date": "2026-12-26"},
            },
        ),
    ]
    with client.app.state.session_factory() as db:
        counts = {}
        for model in (LearningRecord, Room, Post, Comment, Resource, Inspiration):
            counts[model.__name__] = db.scalar(select(func.count()).select_from(model)) or 0
        for rid, body in records:
            db.add(LearningRecord(user_id=uid, id=rid, body=json.dumps(body), deleted=0))
        room = Room(
            code=f"MYDATA-{marker}",
            name=f"{marker}-自习室",
            owner_id=uid,
            visibility="private",
            capacity=50,
        )
        db.add(room)
        db.flush()
        db.add(RoomMember(room_id=room.id, user_id=uid, role="owner", sharing_confirmed=True))
        post = Post(user_id=uid, content=f"{marker}-动态内容")
        db.add(post)
        db.flush()
        db.add(Comment(post_id=post.id, user_id=uid, content=f"{marker}-评论"))
        db.add(
            Resource(
                user_id=uid,
                title=f"{marker}-资料",
                url="https://example.com/a.pdf",
                category="math",
                review_status="approved",
            )
        )
        db.add(Inspiration(user_id=uid, content=f"{marker}-励志", status="approved"))
        db.commit()
        return counts


def _row_counts(client):
    with client.app.state.session_factory() as db:
        return {
            model.__name__: db.scalar(select(func.count()).select_from(model)) or 0
            for model in (
                LearningRecord,
                Room,
                Post,
                Comment,
                Resource,
                Inspiration,
                ResourceFavorite,
            )
        }


def _call_my_data(client, uid, arguments):
    with client.app.state.session_factory() as db:
        return asyncio.run(ai_agent.execute_tool("my_data", arguments, db, None, uid, False))


def test_my_data_returns_own_data_all_sections(client, friend):
    uid_a = _uid(client, "ai1@test.com")
    _seed_user_data(client, uid_a, "A-ONLY")
    # 管理员的房间：A 不是成员，绝不能出现在 A 的 rooms 里。
    with client.app.state.session_factory() as db:
        db.add(
            Room(
                code="MYDATA-ADMIN",
                name="ADMIN-ONLY-房间",
                owner_id=1,
                visibility="private",
                capacity=50,
            )
        )
        db.commit()
    before_call = _row_counts(client)
    result = _call_my_data(client, uid_a, {})
    assert result["scope"].startswith("仅含当前登录用户本人的数据")
    sections = result["sections"]
    assert sections["profile"]["nickname"] == "AI同学"
    assert sections["major"]["major_track"] == "econ"
    assert any(s["name"] == "数学" for s in sections["subjects"]["items"])
    assert any(t["title"] == "A-ONLY-背单词" for t in sections["tasks"]["items"])
    assert any(m["content"] == "A-ONLY-错题内容" for m in sections["mistakes"]["items"])
    assert any(
        s["content"] == "A-ONLY-高数" and s["seconds"] == 1500
        for s in sections["sessions"]["items"]
    )
    assert any(n["name"] == "A-ONLY-节点" for n in sections["time_nodes"]["items"])
    assert any(r["name"] == "A-ONLY-自习室" for r in sections["rooms"]["items"])
    assert not any(r["name"] == "ADMIN-ONLY-房间" for r in sections["rooms"]["items"])
    assert any(p["content"] == "A-ONLY-动态内容" for p in sections["posts"]["items"])
    assert any(c["content"] == "A-ONLY-评论" for c in sections["comments"]["items"])
    assert any(r["title"] == "A-ONLY-资料" for r in sections["resources"]["items"])
    assert any(i["content"] == "A-ONLY-励志" for i in sections["inspirations"]["items"])
    # 只读：调用不产生任何行。
    assert _row_counts(client) == before_call


def test_my_data_never_returns_other_users_data_and_switches_cleanly(client, friend):
    uid_a = _uid(client, "ai1@test.com")
    uid_b = _add_member(client, "b2@test.com", "B同学")
    _seed_user_data(client, uid_a, "A-ONLY")
    _seed_user_data(client, uid_b, "B-ONLY")
    as_a = json.dumps(_call_my_data(client, uid_a, {}), ensure_ascii=False)
    as_b = json.dumps(_call_my_data(client, uid_b, {}), ensure_ascii=False)
    # A 侧看不到 B 的任何数据与身份；反之亦然（切账号即换数据源）。
    assert "B-ONLY" not in as_a and "b2@test.com" not in as_a and "B同学" not in as_a
    assert "A-ONLY" not in as_b and "ai1@test.com" not in as_b and "AI同学" not in as_b
    assert "A-ONLY-背单词" in as_a and "B-ONLY-背单词" in as_b
    # 不泄露任何账号的密钥哈希、角色与登录邮箱。
    assert "password_hash" not in as_a and "password_hash" not in as_b
    assert "admin@test.com" not in as_a and "admin@test.com" not in as_b


def test_my_data_sections_filter_and_validation(client, friend):
    uid_a = _uid(client, "ai1@test.com")
    _seed_user_data(client, uid_a, "A-ONLY")
    result = _call_my_data(client, uid_a, {"sections": ["tasks"], "limit": 5})
    assert list(result["sections"].keys()) == ["tasks"]
    assert any(t["title"] == "A-ONLY-背单词" for t in result["sections"]["tasks"]["items"])
    with pytest.raises(ValidationError):
        _call_my_data(client, uid_a, {"sections": ["admin_audit"]})
    with pytest.raises(ValidationError):
        _call_my_data(client, uid_a, {"sections": [], "limit": 0})


def test_my_data_end_to_end_via_chat(client, friend, monkeypatch):
    """模型调 my_data 后复盘作答：工具走真实 execute_tool，只 mock 模型本身。"""
    uid_a = _uid(client, "ai1@test.com")
    _seed_user_data(client, uid_a, "A-ONLY")
    authorize_test_model(monkeypatch, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    fake_model_step(
        monkeypatch,
        [
            [
                tool_call("c1", "my_data", {"sections": ["tasks", "major"]}),
            ]
        ],
        final="你的专业方向是 econ，有 1 个待办任务。",
    )
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    result = client.post(
        "/api/v1/ai/chat",
        headers=friend,
        json={
            "content": "看看我的任务和专业方向",
            "conversation_id": cid,
            "use_tools": True,
            "use_learning_records": True,
        },
    )
    assert result.status_code == 200, result.text
    data = result.json()["data"]
    assert [t["name"] for t in data["tools"]] == ["my_data"]
    assert data["tools"][0]["status"] == "done"
