import json

from sqlalchemy import insert, literal, or_, select

from app.errors import ApiError
from app.models.ai import AIConversation, AIConversationBranch, AIInheritedMessage, AIMessage
from .ai_stream import assistant_message_state
from app.infra.services.write_guard import account_write


def conversation_messages(cid):
    inherited = select(AIInheritedMessage.message_id).where(
        AIInheritedMessage.conversation_id == cid
    )
    return select(AIMessage).where(
        or_(AIMessage.conversation_id == cid, AIMessage.id.in_(inherited))
    )


def create_branch(db, uid, cid, body):
    with account_write(db, uid):
        parent = db.scalar(
            select(AIConversation)
            .where(AIConversation.id == cid, AIConversation.user_id == uid)
            .with_for_update()
        )
        if parent is None:
            raise ApiError(404, 40401, "对话不存在")
        existing = db.scalar(
            select(AIConversationBranch).where(
                AIConversationBranch.parent_id == cid,
                AIConversationBranch.request_id == str(body.request_id),
            )
        )
        if existing:
            if existing.message_id != body.message_id:
                raise ApiError(409, 40901, "此请求已用于另一个分支起点")
            return db.get(AIConversation, existing.conversation_id)
        history = conversation_messages(cid)
        anchor = db.scalar(history.where(AIMessage.id == body.message_id))
        if anchor is None:
            raise ApiError(404, 40401, "消息不存在")
        trace = json.loads(anchor.tool_trace or "{}")
        if (
            anchor.role != "assistant"
            or not anchor.content.strip()
            or trace.get("truncated")
            or assistant_message_state(trace) != "succeeded"
        ):
            raise ApiError(409, 40901, "请选择已完整生成的回答")
        branch = AIConversation(
            user_id=uid, title=("分支 · " + (parent.title or "新对话"))[:80], scene=parent.scene
        )
        db.add(branch)
        db.flush()
        db.add(
            AIConversationBranch(
                conversation_id=branch.id,
                parent_id=cid,
                message_id=anchor.id,
                request_id=str(body.request_id),
            )
        )
        # Keep canonical message IDs so source deletion also removes inherited context.
        prefix = history.where(AIMessage.id <= anchor.id).with_only_columns(
            literal(branch.id), AIMessage.id
        )
        db.execute(
            insert(AIInheritedMessage).from_select(["conversation_id", "message_id"], prefix)
        )
        db.commit()
        return branch
