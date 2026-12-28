import json
from uuid import uuid4

from sqlalchemy import func, select

from app.models.ai import AIConversation, AIMessage, AIWalletEvent, AIWalletQuote, AIWalletRun
from app.tests.ai_history_fixtures import history_owner
from app.tests.conftest import login

PATH = "/api/v1/ai/conversations"


def add_message(client, cid, role, content, trace=None):
    with client.app.state.session_factory() as db:
        row = AIMessage(
            conversation_id=cid, role=role, content=content, tool_trace=json.dumps(trace or {})
        )
        db.add(row)
        db.commit()
        return row.id


def test_branch_links_exact_prefix_and_deletion_removes_shared_context(client, history_owner):
    def detail(cid):
        return client.get(f"{PATH}/{cid}", headers=history_owner).json()["data"]

    def fork(cid, mid, request_id=None):
        return client.post(
            f"{PATH}/{cid}/branches",
            headers=history_owner,
            json={"message_id": mid, "request_id": request_id or str(uuid4())},
        )

    parent = client.post(
        PATH, headers=history_owner, json={"title": "作文", "scene": "essay"}
    ).json()["data"]["id"]
    first = add_message(client, parent, "user", "帮我改开头")
    anchor = add_message(
        client,
        parent,
        "assistant",
        "从主题句开始",
        {"draft_focus": {"minutes": 20}, "run_id": "original"},
    )
    later = add_message(client, parent, "assistant", "后续问题的回答")
    key = str(uuid4())
    branch = fork(parent, anchor, key).json()["data"]["id"]
    assert fork(parent, anchor, key).json()["data"]["id"] == branch
    assert fork(parent, later, key).status_code == 409
    view = detail(branch)
    assert view["scene"] == "essay" and view["parent_id"] == parent
    assert [m["id"] for m in view["messages"]] == [first, anchor]
    assert all(m["inherited"] for m in view["messages"])
    assert not {"draft_focus", "run_id", "task_import", "receipt"} & view["messages"][1].keys()
    assert [m["id"] for m in detail(parent)["messages"]] == [first, anchor, later]
    local = add_message(client, branch, "assistant", "分支里自己的回答")
    nested = fork(branch, local).json()["data"]["id"]
    assert [m["id"] for m in detail(nested)["messages"]] == [first, anchor, local]
    assert fork(branch, later).status_code == 404
    assert fork(branch, first).status_code == 409
    pending = add_message(client, branch, "assistant", "正在生成", {"state": "streaming"})
    assert fork(branch, pending).status_code == 409
    shortened = add_message(
        client, branch, "assistant", "未写完", {"state": "succeeded", "truncated": True}
    )
    assert fork(branch, shortened).status_code == 409
    other = login(client, "admin@test.com", "Admin2028")["access_token"]
    response = client.post(
        f"{PATH}/{parent}/branches",
        headers={"Authorization": f"Bearer {other}"},
        json={"message_id": anchor, "request_id": key},
    )
    assert response.status_code == 404
    assert client.delete(f"{PATH}/{parent}", headers=history_owner).status_code == 200
    assert detail(branch)["parent_id"] is None
    assert [m["id"] for m in detail(nested)["messages"]] == [local]
    with client.app.state.session_factory() as db:
        for table in (AIWalletRun, AIWalletQuote, AIWalletEvent):
            assert db.scalar(select(func.count()).select_from(table)) == 0
        assert db.scalar(select(func.count()).select_from(AIConversation)) == 2


def test_wallet_branch_context_follows_source_deletion(client, history_owner):
    from app.modules.ai.schemas.ai import AIPlatformChatInput
    from app.modules.ai.services.ai_wallet import _prepare_context
    from app.time import utcnow

    cid = client.post(PATH, headers=history_owner, json={}).json()["data"]["id"]
    add_message(client, cid, "user", "起始问题")
    mid = add_message(client, cid, "assistant", "第一条完整回答")
    add_message(client, cid, "user", "不在分支内")
    branch = client.post(
        f"{PATH}/{cid}/branches",
        headers=history_owner,
        json={"message_id": mid, "request_id": str(uuid4())},
    ).json()["data"]["id"]

    def context():
        with client.app.state.session_factory() as db:
            db.info["settings"] = client.app.state.settings
            uid = db.get(AIConversation, branch).user_id
            body = AIPlatformChatInput(model_id="auto", conversation_id=branch, content="分支追问")
            _, rows, _ = _prepare_context(db, uid, body, utcnow())
            return [item["content"] for item in rows]

    assert context() == ["起始问题", "第一条完整回答", "分支追问"]
    assert client.delete(f"{PATH}/{cid}", headers=history_owner).is_success
    assert context() == ["分支追问"]
