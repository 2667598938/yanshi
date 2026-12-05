"""Persist Owner catalog refreshes. The caller handles network access, audit and commit."""
import re
from datetime import datetime, timedelta

from sqlalchemy import or_, select, tuple_, update
from sqlalchemy.orm import aliased

from ..errors import ApiError
from ..models import AIPlatformConnection as Connection, AIPlatformModel as Model
from ..serializers import iso
from ..time import utcnow
from .ai import CATALOG_CAPABILITIES, CATALOG_MAX_MODELS


MAX_CATALOG_MODELS = CATALOG_MAX_MODELS
_FRESH_FOR = timedelta(hours=24)
_EPOCH = datetime(1970, 1, 1)
_CAPABILITIES = frozenset(CATALOG_CAPABILITIES)
_ERROR_CODES = frozenset({
    'AI_KEY_INVALID', 'AI_PERMISSION_DENIED', 'AI_NO_QUOTA', 'AI_NO_MODELS_API',
    'AI_UPSTREAM_TIMEOUT', 'AI_RATE_LIMITED', 'AI_UPSTREAM_ERROR', 'AI_CATALOG_INCOMPLETE',
    'AI_MODELS_EMPTY', 'AI_OUTBOUND_BLOCKED', 'AI_UPSTREAM_PROTOCOL',
})


def _invalid():
    return ApiError(502, 50201, '上游模型目录格式无效')


def _identifier(value, maximum, allow_empty=False):
    if not isinstance(value, str) or len(value) > maximum or value != value.strip():
        raise _invalid()
    if (not value and not allow_empty) or '://' in value or re.search(r'[\x00-\x1f\x7f]', value):
        raise _invalid()
    return value


def _entries(models):
    if not isinstance(models, list):
        raise _invalid()
    entries = {}
    for item in models:
        if not isinstance(item, dict) or not item.keys() <= {
            'upstream_model_id', 'upstream_version', 'context_limit', 'declared_capabilities',
        }:
            raise _invalid()
        key = (_identifier(item.get('upstream_model_id'), 200), _identifier(item.get('upstream_version', ''), 128, True))
        caps = item.get('declared_capabilities', {})
        if not isinstance(caps, dict) or not caps.keys() <= _CAPABILITIES or any(type(v) is not bool for v in caps.values()):
            raise _invalid()
        limit = item.get('context_limit')
        if limit is not None and (type(limit) is not int or not 1 <= limit <= 2**31 - 1):
            raise _invalid()
        if key in entries:
            raise _invalid()
        entries[key] = (caps.copy(), limit)
    return entries


def list_models(db, connection_id, *, offset=0, limit=200):
    if type(offset) is not int or not 0 <= offset <= 2**31 - 1 or type(limit) is not int or not 1 <= limit <= 200:
        raise ApiError(400, 40001, '目录分页参数无效')
    page = select(Model).where(Model.connection_id == connection_id).order_by(
        Model.upstream_model_id, Model.upstream_version
    ).offset(offset).limit(limit + 1).subquery()
    item = aliased(Model, page)
    statement = select(
        Connection.enabled, Connection.health_status, Connection.credential_version,
        Connection.catalog_credential_version, Connection.catalog_success_us, Connection.catalog_success_at,
        Connection.catalog_failure_at, Connection.catalog_error_code, item,
    ).select_from(Connection).outerjoin(item, item.connection_id == Connection.connection_id).where(
        Connection.connection_id == connection_id
    ).order_by(
        item.upstream_model_id, item.upstream_version
    ).execution_options(populate_existing=True)
    rows = db.execute(statement).all()
    if not rows:
        raise ApiError(404, 40401, '平台连接不存在')
    head = rows[0]
    fresh = (head.enabled and head.health_status == 'catalog_ok'
             and head.catalog_credential_version == head.credential_version
             and head.catalog_success_at is not None and head.catalog_success_at > utcnow() - _FRESH_FOR)
    models = []
    has_more = len(rows) > limit
    for row in rows[:limit]:
        model = row[-1]
        if model is not None:
            models.append({
                'upstream_model_id': model.upstream_model_id, 'upstream_version': model.upstream_version,
                'state': model.state, 'declared_capabilities': model.declared_capabilities,
                'verified_capabilities': model.verified_capabilities, 'context_limit': model.context_limit,
                'last_seen_at': iso(model.last_seen_at),
                'freshness': 'fresh' if fresh and model.last_seen_us == head.catalog_success_us else 'stale',
            })
    return {
        'connection_id': connection_id, 'health_status': head.health_status, 'last_success_at': iso(head.catalog_success_at),
        'last_failure_at': iso(head.catalog_failure_at), 'last_error_code': head.catalog_error_code,
        'freshness': 'fresh' if fresh else 'stale', 'models': models,
        'offset': offset, 'limit': limit, 'has_more': has_more, 'next_offset': offset + limit if has_more else None,
    }


def save_refresh(db, connection_id, *, expected_revision, credential_version, started_at, models=None, error_code=None):
    """Accept a complete snapshot or a known failure code, serialized with connection mutations."""
    if not isinstance(started_at, datetime) or started_at.tzinfo is not None:
        raise ValueError('需要 UTC 刷新开始时间')
    if type(expected_revision) is not int or expected_revision < 1 or type(credential_version) is not int or credential_version < 1:
        raise ValueError('需要有效的连接与凭据版本')
    if (models is None) == (error_code is None) or (
        error_code is not None and (not isinstance(error_code, str) or error_code not in _ERROR_CODES)
    ):
        raise _invalid()
    entries = None
    if models is not None:
        if isinstance(models, list) and len(models) > MAX_CATALOG_MODELS:
            error_code = 'AI_CATALOG_INCOMPLETE'
        else:
            try:
                entries = _entries(models)
            except ApiError:
                error_code = 'AI_UPSTREAM_PROTOCOL'
    # Integer microseconds preserve ordering on backends whose DATETIME truncates fractions.
    stamp = (started_at - _EPOCH) // timedelta(microseconds=1)
    finished = utcnow()
    values = {'catalog_attempt_us': stamp}
    if entries is None:
        values.update(health_status='catalog_error', catalog_failure_at=finished, catalog_error_code=error_code)
    else:
        values.update(health_status='catalog_ok', catalog_success_at=finished, catalog_success_us=stamp,
                      catalog_credential_version=credential_version)
    claim = update(Connection).where(
        Connection.connection_id == connection_id, Connection.enabled.is_(True),
        Connection.revision == expected_revision, Connection.credential_version == credential_version,
        or_(Connection.catalog_attempt_us.is_(None), Connection.catalog_attempt_us < stamp),
    ).values(**values)
    if db.execute(claim).rowcount != 1:
        raise ApiError(409, 40901, '平台连接或目录已更新，请重新刷新')
    if entries:
        # Historical versions can accumulate. Load only identities in this bounded refresh,
        # with batches small enough for SQLite installations with a 999-parameter limit.
        keys = list(entries)
        existing = {}
        for start in range(0, len(keys), 400):
            query = select(Model).where(
                Model.connection_id == connection_id,
                tuple_(Model.upstream_model_id, Model.upstream_version).in_(keys[start:start + 400]),
            ).with_for_update().execution_options(populate_existing=True)
            existing.update(((row.upstream_model_id, row.upstream_version), row) for row in db.scalars(query))
        for (model_id, version), (capabilities, limit) in entries.items():
            row = existing.get((model_id, version))
            if row is None:
                row = Model(connection_id=connection_id, upstream_model_id=model_id, upstream_version=version,
                            state='discovered', verified_capabilities={})
                db.add(row)
            row.declared_capabilities = capabilities
            row.context_limit = limit
            row.last_seen_us = stamp
            row.last_seen_at = finished
    db.flush()
    return list_models(db, connection_id)
