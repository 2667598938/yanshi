"""Shared chronological complete-turn projection for wallet quote/run and inactive forks."""

import json

from .ai_stream import assistant_message_state


def bounded_complete_turns(history, *, coverage=None):
    pairs = []
    history_size = 0
    # Work backwards in adjacent question/answer pairs. Never splice an orphan
    # into a different turn or let one interrupted attempt hide earlier successes.
    answer = None
    turns = 0
    for row in history:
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
        except (TypeError, ValueError):
            continue
        if (
            not isinstance(trace, dict)
            or assistant_message_state(trace) != "succeeded"
            or trace.get("truncated")
        ):
            continue
        if turns == 4:
            if coverage is not None:
                coverage["omitted_by"] = "turn_limit"
            break
        extra = len(row.content.encode()) + len(previous.content.encode()) + 128
        if history_size + extra > 16384:
            if coverage is not None:
                coverage["omitted_by"] = "byte_limit"
            break
        history_size += extra
        pairs.insert(0, (row, previous))
        turns += 1
        if turns == 4 and coverage is None:
            break
    if coverage is not None:
        coverage["included_turns"] = turns
    return pairs, history_size
