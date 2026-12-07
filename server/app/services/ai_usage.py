"""跨进程持久化每日请求预算；失败尝试也占预算，避免失败重试绕过限额。

P5：limit 为 None 表示不限量（VIP 包月用户在有效期内），只计数不设上限。
超额提示由调用方传入 exhausted_message，须明确说明是哪档额度、如何开通，
且声明不会自动扣费；不静默扣费。
"""

from datetime import timedelta
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from ..errors import ApiError
from ..models.ai import AIUsageDaily
from ..time import utcnow


def day_key():
    return (utcnow() + timedelta(hours=8)).date().isoformat()


def _ensure_row(db, user_id, day):
    if not db.get(AIUsageDaily, (user_id, day)):
        try:
            with db.begin_nested():
                db.add(AIUsageDaily(user_id=user_id, day=day))
                db.flush()
        except IntegrityError:
            pass


def reserve(db, user_id, limit, exhausted_message=None):
    day = day_key()
    _ensure_row(db, user_id, day)
    if limit is None:
        # 不限量档：只计数，不设上限。
        db.execute(
            update(AIUsageDaily)
            .where(AIUsageDaily.user_id == user_id, AIUsageDaily.day == day)
            .values(requests=AIUsageDaily.requests + 1)
        )
        db.commit()
        return day
    changed = db.execute(
        update(AIUsageDaily)
        .where(
            AIUsageDaily.user_id == user_id,
            AIUsageDaily.day == day,
            AIUsageDaily.requests < limit,
        )
        .values(requests=AIUsageDaily.requests + 1)
    ).rowcount
    if changed != 1:
        db.rollback()
        raise ApiError(
            429, 42901,
            exhausted_message
            or "今日 AI 请求额度已用完，次日北京时间零点重置",
        )
    db.commit()
    return day


def used_today(db, user_id):
    row = db.get(AIUsageDaily, (user_id, day_key()))
    return row.requests if row else 0


def finish(db, user_id, day, result=None):
    values = (
        {"failed": AIUsageDaily.failed + 1}
        if result is None
        else {
            "succeeded": AIUsageDaily.succeeded + 1,
            "prompt_tokens": AIUsageDaily.prompt_tokens
            + max(0, int(result.get("prompt_tokens") or 0)),
            "completion_tokens": AIUsageDaily.completion_tokens
            + max(0, int(result.get("completion_tokens") or 0)),
        }
    )
    db.execute(
        update(AIUsageDaily)
        .where(AIUsageDaily.user_id == user_id, AIUsageDaily.day == day)
        .values(**values)
    )
    db.commit()


def summary(db, user_id, limit):
    day = day_key()
    row = db.get(AIUsageDaily, (user_id, day))
    used = row.requests if row else 0
    return {
        "day": day,
        "timezone": "Asia/Shanghai",
        "daily_limit": limit,
        "remaining": None if limit is None else max(0, limit - used),
        **{
            key: getattr(row, key) if row else 0
            for key in (
                "requests",
                "succeeded",
                "failed",
                "prompt_tokens",
                "completion_tokens",
            )
        },
    }


def platform_attempt_view(row):
    from ..serializers import iso
    from ..time import utcnow

    status = row.status
    error = row.error
    if status == 'dispatching' and (utcnow() - row.created_at).total_seconds() >= 120:
        status, error = 'unknown', 'attempt_expired'
    return {
        'id': row.id, 'model_id': row.model_id, 'connection_id': row.connection_id,
        'actor_id': row.actor_id, 'capability': row.capability, 'status': status, 'error': error,
        'usage_quality': row.usage_quality, 'input_tokens': row.input_tokens, 'output_tokens': row.output_tokens,
        'usage_details': row.usage_details, 'provider_request_id': row.provider_request_id, 'latency_ms': row.latency_ms,
        'cost_minor': row.cost_minor, 'estimated_cost_minor': row.estimated_cost_minor,
        'reserved_cost_minor': row.reserved_cost_minor, 'reserved_currency': row.reserved_currency,
        'currency': row.currency, 'created_at': iso(row.created_at),
    }
