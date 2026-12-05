"""Conservative reservation for Owner capability probes, separate from user metering."""

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from ..errors import ApiError
from ..models import AIOwnerProbeDaily
from .ai_usage import day_key


def quote(settings, identity, capability):
    if not settings.ai_owner_probe_daily_attempts or not settings.ai_owner_probe_daily_budget_micros:
        raise ApiError(409, 40901, "Owner 实测预算未启用")
    quotes = [
        item for item in settings.ai_owner_probe_quotes
        if (item.connection_id, item.model, item.version, item.capability) == (*identity, capability)
    ]
    if len(quotes) != 1 or quotes[0].max_cost_micros > settings.ai_owner_probe_daily_budget_micros:
        raise ApiError(409, 40901, "该能力缺少有效的 Owner 实测报价")
    return {
        "max_cost_micros": quotes[0].max_cost_micros,
        "currency": settings.ai_owner_probe_currency,
    }


def reserve(db, settings, price):
    amount = price["max_cost_micros"]
    day = day_key()
    if db.get(AIOwnerProbeDaily, day) is None:
        try:
            with db.begin_nested():
                db.add(AIOwnerProbeDaily(day=day, reserved_micros=0, attempts=0))
                db.flush()
        except IntegrityError:
            pass
    available = settings.ai_owner_probe_daily_budget_micros - amount
    changed = db.execute(
        update(AIOwnerProbeDaily).where(
            AIOwnerProbeDaily.day == day,
            AIOwnerProbeDaily.reserved_micros <= available,
            AIOwnerProbeDaily.attempts < settings.ai_owner_probe_daily_attempts,
        ).values(
            reserved_micros=AIOwnerProbeDaily.reserved_micros + amount,
            attempts=AIOwnerProbeDaily.attempts + 1,
        )
    ).rowcount
    if changed != 1:
        raise ApiError(429, 42901, "Owner 实测预算已用完")
