"""Shared generation admission. Mutations run under the existing configuration lock."""

from datetime import UTC
from uuid import uuid4

from app.errors import ApiError
from app.modules.ai.schemas.ai import AITrafficPolicy

from .ai_model_governance import record_change

DEFAULTS = AITrafficPolicy().model_dump()
TRANSIENT = {
    "provider_unavailable",
    "provider_timeout",
    "provider_rate_limited",
    "provider_incomplete",
    "provider_failed",
    "usage_unverified",
    "provider_model_mismatch",
}


def _seconds(at):
    return int(at.replace(tzinfo=UTC).timestamp())


def policy(row):
    return row.traffic_policy or DEFAULTS


def status(row, at):
    state = row.traffic_state or {}
    now = _seconds(at)
    count = state.get("count", 0) if state.get("minute") == now // 60 else 0
    until = state.get("until", 0)
    limit = policy(row)["requests_per_minute"]
    return {
        "circuit": "open" if until > now else "half_open" if until else "closed",
        "remaining_seconds": max(0, until - now),
        "minute_requests": count,
        "rate_limited": bool(limit and count >= limit),
        "failures": state.get("failures", 0),
    }


def blocked(row, at):
    health = status(row, at)
    if health["circuit"] == "open":
        return "circuit_open"
    if health["rate_limited"]:
        return "channel_limit"
    return None


def admit(row, at, timeout):
    """Take one fixed UTC-minute slot and at most one half-open trial lease."""
    reason = blocked(row, at)
    if reason:
        raise ApiError(429, 42927, "模型渠道正在冷却或已达到每分钟限额，请稍后重试")
    config = policy(row)
    if not (config["requests_per_minute"] or config["failure_threshold"]):
        return None
    health = status(row, at)
    state = dict(row.traffic_state or {})
    now = _seconds(at)
    if health["circuit"] == "half_open":
        state.update(epoch=str(uuid4()), until=now + timeout + 30, trial=True)
    state.update(minute=now // 60, count=health["minute_requests"] + 1)
    if not state.get("epoch"):
        state["epoch"] = str(uuid4())
    row.traffic_state = state
    return state["epoch"]


def observe(db, row, epoch, reason, actor_id, at):
    """Ignore late completions from before a trip, reset, or expired trial lease."""
    state = dict(row.traffic_state or {})
    config = policy(row)
    threshold = config["failure_threshold"]
    if not epoch or epoch != state.get("epoch") or not threshold:
        return
    trial = state.get("trial", False)
    if reason is None:
        state["failures"] = 0
        if trial:
            state.update(epoch=str(uuid4()), trial=False, until=0)
            record_change(db, actor_id, "circuit.close", row.id, {})
    elif reason in TRANSIENT or trial:
        state["failures"] = state.get("failures", 0) + 1
        if trial or state["failures"] >= threshold:
            delay = config["cooldown_seconds"]
            state.update(epoch=str(uuid4()), trial=False, until=_seconds(at) + delay)
            record_change(
                db, actor_id, "circuit.open", row.id, {"reason": reason, "cooldown_seconds": delay}
            )
    row.traffic_state = state
