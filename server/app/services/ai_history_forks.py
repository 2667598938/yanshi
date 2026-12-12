"""AI-D07 internal read-side candidate, not its public transport contract.

Reference only existing complete turns (no duplicated conversation text); a late
root completion cannot enter a saved list of message IDs. The database cascades
disposal of dangling pointer rows, never keeps a copy of a deleted message.
No fork writer, public route, sharing, quote, dispatch, or billing activation.
"""

from uuid import uuid4

from sqlalchemy import select

from ..errors import ApiError
from ..models.ai import AIConversation, AIHistoryFork, AIHistoryForkPair, AIMessage
from .ai_history_turns import bounded_complete_turns


def unavailable():
    return ApiError(404, 40401, "分支或历史节点不可用")


def _read_pairs(db, user_id, conversation_id, fork_id):
    fork = db.scalar(
        select(AIHistoryFork)
        .join(AIConversation)
        .where(
            AIHistoryFork.id == fork_id,
            AIHistoryFork.conversation_id == conversation_id,
            AIConversation.user_id == user_id,
        )
    )
    if fork is None:
        raise unavailable()
    refs = list(
        db.scalars(
            select(AIHistoryForkPair)
            .where(AIHistoryForkPair.fork_id == fork.id)
            .order_by(AIHistoryForkPair.position)
        )
    )
    if len(refs) != fork.pair_count:
        raise unavailable()
    ids = [i for pair in refs for i in (pair.question_id, pair.answer_id)]
    rows = {
        m.id: m
        for m in db.scalars(
            select(AIMessage).where(
                AIMessage.conversation_id == conversation_id, AIMessage.id.in_(ids)
            )
        )
    }
    if len(rows) != len(ids):
        raise unavailable()
    pairs, _ = bounded_complete_turns([rows[i] for i in reversed(ids)])
    if [(q.id, a.id) for q, a in pairs] != [(r.question_id, r.answer_id) for r in refs]:
        raise unavailable()
    return pairs


def read_fork(db, user_id, conversation_id, fork_id):
    return [(q.content, a.content) for q, a in _read_pairs(db, user_id, conversation_id, fork_id)]


def fork_at(db, user_id, conversation_id, answer_id, *, parent_id=None):
    """Caller owns transaction; never copy content or append a branch message to legacy history."""
    if parent_id is None:
        # Check ownership before reading any content, not just on the presentation layer.
        if (
            db.scalar(
                select(AIConversation.id).where(
                    AIConversation.id == conversation_id, AIConversation.user_id == user_id
                )
            )
            is None
        ):
            raise unavailable()
        rows = db.scalars(
            select(AIMessage)
            .where(AIMessage.conversation_id == conversation_id, AIMessage.id <= answer_id)
            .order_by(AIMessage.id.desc())
            .limit(64)
        )
        pairs, _ = bounded_complete_turns(rows)
    else:
        pairs = _read_pairs(db, user_id, conversation_id, parent_id)
    stop = next((i + 1 for i, (_, a) in enumerate(pairs) if a.id == answer_id), None)
    if stop is None:
        raise unavailable()
    chosen = pairs[:stop]
    fork = AIHistoryFork(
        id=str(uuid4()),
        conversation_id=conversation_id,
        parent_id=parent_id,
        pair_count=len(chosen),
    )
    db.add(fork)
    db.flush()
    db.add_all(
        AIHistoryForkPair(fork_id=fork.id, position=i, question_id=q.id, answer_id=a.id)
        for i, (q, a) in enumerate(chosen)
    )
    db.flush()
    return fork.id
