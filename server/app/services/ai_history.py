import json

from sqlalchemy import insert, literal, or_, select

from ..errors import ApiError
from ..models.ai import AIConversation, AIConversationBranch, AIInheritedMessage, AIMessage
from .ai_stream import assistant_message_state
from .write_guard import account_write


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


# Keep a hard bound on storage reads even for long runs of failed attempts.
HISTORY_SCAN_ROWS = 512
HISTORY_MAX_TURNS = 4


def project_complete_turns(rows, *, byte_budget, more_rows=False):
    """Project nearest delivered question/answer pairs, newest first.

    Failed, canceled, orphaned and malformed rows aren't usable history.
    A paid, explicitly succeeded but output-limited response remains eligible
    for continuation; it is paired with its original question.
    """
    pairs = []
    used = 0
    reason = None
    answer = None
    for row in rows:
        if row.role == "assistant":
            answer = row
            continue
        previous, answer = answer, None
        if row.role != "user" or previous is None:
            continue
        if any(not item.content or item.image_keys not in ("[]", None) for item in (row, previous)):
            continue
        try:
            trace = json.loads(previous.tool_trace or "{}")
        except (TypeError, ValueError, RecursionError):
            continue
        if not isinstance(trace, dict) or assistant_message_state(trace) != "succeeded":
            continue
        turn_bytes = len(row.content.encode()) + len(previous.content.encode()) + 128
        if len(pairs) >= HISTORY_MAX_TURNS:
            reason = "turn_limit"
            break
        if used + turn_bytes > byte_budget:
            reason = "byte_limit"
            break
        pairs.insert(0, (row, previous))
        used += turn_bytes
    if reason is None and more_rows:
        # The bounded scan cannot establish whether older valid turns exist.
        reason = "scan_limit"
    return pairs, used, {"included_turns": len(pairs), "omitted_by": reason}
