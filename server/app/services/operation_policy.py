"""Validated operational settings. Deployment gates and payment rules stay independent."""

import json
from datetime import timedelta

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from ..errors import ApiError
from ..models import Config
from ..time import utcnow

KEY = "operations.policy.v1"


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    auto_dispatch: bool = False
    alerts: bool = True
    first_minutes: int = Field(default=30, ge=1, le=10080)
    resolution_minutes: int = Field(default=1440, ge=1, le=43200)
    mail_paused: bool = False
    mail_batch: int = Field(default=20, ge=1, le=100)
    checks_paused: bool = False
    check_days: int = Field(default=7, ge=1, le=31)
    check_batch: int = Field(default=4, ge=1, le=20)
    check_interval_minutes: int = Field(default=1, ge=1, le=1440)


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    expected_revision: int = Field(ge=0)
    values: Policy
    reason: str = Field(min_length=1, max_length=180)

    @model_validator(mode="after")
    def complete(self):
        if set(self.values.model_fields_set) != set(Policy.model_fields):
            raise ValueError("提交完整运营设置")
        if self.values.first_minutes > self.values.resolution_minutes:
            raise ValueError("解决时限不能早于首响")
        return self


def defaults(settings):
    return Policy(
        auto_dispatch=getattr(settings, "support_auto_dispatch", False),
        alerts=getattr(settings, "support_sla_alerts", True),
        first_minutes=max(
            1, min(10080, int(getattr(settings, "support_first_response_minutes", 30) or 30))
        ),
        resolution_minutes=max(
            1, min(43200, int(getattr(settings, "support_resolution_minutes", 1440) or 1440))
        ),
    )


def _read(db):
    return db.scalar(select(Config.config_value).where(Config.config_key == KEY))


def current(db, settings):
    raw = _read(db)
    return Policy.model_validate(json.loads(raw)["values"]) if raw else defaults(settings)


def snapshot(db, settings):
    raw = _read(db)
    base = defaults(settings).model_dump()
    record = json.loads(raw) if raw else dict(revision=0, values=base, previous=None)
    return {
        **record,
        "defaults": base,
        "checks_enabled": settings.commerce_reconciliation_enabled,
        "alerts_enabled": settings.support_sla_alerts,
    }


def save(db, settings, body, actor):
    raw = _read(db)
    old = json.loads(raw) if raw else dict(revision=0, values=defaults(settings).model_dump())
    conflict = ApiError(409, 40902, "运营配置已更新，请重新读取后比较")
    if old["revision"] != body.expected_revision:
        raise conflict
    value = dict(
        revision=old["revision"] + 1, previous=old["values"], values=body.values.model_dump()
    )
    fields = dict(config_value=json.dumps(value), updated_by=actor, updated_at=utcnow())
    try:
        if raw is None:
            db.add(Config(config_key=KEY, **fields))
            db.flush()
        elif not db.execute(
            update(Config)
            .where(Config.config_key == KEY, Config.config_value == raw)
            .values(**fields)
        ).rowcount:
            raise conflict
    except IntegrityError:
        db.rollback()
        raise conflict from None
    return value


def claim_checks(db, minutes, now):
    """Serialize periodic polling across workers, while keeping manual checks independent."""
    key = "operations.last_check"
    cutoff = (now - timedelta(minutes=minutes)).isoformat()
    stamp = now.isoformat()
    if not db.execute(
        update(Config)
        .where(Config.config_key == key, Config.config_value <= cutoff)
        .values(config_value=stamp)
    ).rowcount:
        if db.get(Config, key):
            return False
        db.add(Config(config_key=key, config_value=stamp))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    return True
