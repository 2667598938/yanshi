"""Model publication, capability evidence and account-level admission. Caller owns commit."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from ..errors import ApiError
from ..models import AIPlatformConnection as Connection, AIPlatformModel as Model, User
from ..serializers import iso
from ..time import utcnow
from .ai import CATALOG_CAPABILITIES
from .features import is_vip


_MAX_USERS = 200
_ROLES = {'member', 'admin'}
_MEMBERSHIPS = {'free', 'vip'}
_FRESH_FOR = timedelta(hours=24)
_PROBE_CAPABILITIES = frozenset(CATALOG_CAPABILITIES) | {'context_limit'}
_PROBE_REASONS = {
    'response_mismatch', 'upstream_rejected', 'timeout', 'transport_error', 'invalid_response',
    'unreported_usage', 'incomplete_stream', 'unsupported_protocol', 'upstream_identity_mismatch',
}


def _conflict():
    return ApiError(409, 40901, '模型、凭据或目录已更新，请刷新后重试')


def _rows(db, identity, *, lock):
    cid, mid, version = identity
    connection = select(
        Connection.connection_id, Connection.enabled, Connection.revision, Connection.credential_version,
        Connection.health_status, Connection.catalog_credential_version, Connection.catalog_success_us,
        Connection.catalog_success_at,
    ).where(Connection.connection_id == cid)
    model = select(Model).where(Model.connection_id == cid, Model.upstream_model_id == mid,
                                Model.upstream_version == version).execution_options(populate_existing=True)
    if lock:
        if db.get_bind().dialect.name == 'sqlite':
            # SQLite ignores FOR UPDATE. Claim the writer before reading either row.
            db.execute(update(Connection).where(Connection.connection_id == cid)
                       .values(revision=Connection.revision).execution_options(synchronize_session=False))
        connection = connection.with_for_update()
        model = model.with_for_update()
    c = db.execute(connection).one_or_none()
    m = db.scalar(model)
    if c is None or m is None:
        raise ApiError(404, 40401, '平台模型不存在')
    return c, m


def _at_revision(db, identity, revision, *, lock=True):
    if type(revision) is not int or revision < 1:
        raise ApiError(400, 40001, '模型版本无效')
    c, m = _rows(db, identity, lock=lock)
    if m.revision != revision:
        raise _conflict()
    return c, m


def _fresh(c, m):
    return bool(c.enabled and c.health_status == 'catalog_ok' and c.catalog_credential_version == c.credential_version
                and c.catalog_success_at and c.catalog_success_at > utcnow() - _FRESH_FOR
                and c.catalog_success_us is not None and m.last_seen_us == c.catalog_success_us)


def _unambiguous(db, c, m, *, lock=True):
    # Current adapters send only the upstream model ID on inference requests.
    other = select(Model.upstream_version).where(
        Model.connection_id == m.connection_id, Model.upstream_model_id == m.upstream_model_id,
        Model.upstream_version != m.upstream_version, Model.last_seen_us == c.catalog_success_us,
    ).limit(1)
    if lock:
        other = other.with_for_update()
    return db.scalar(other) is None


def _current_binding(c, m, record):
    return (isinstance(record, dict) and type(record.get('credential_version')) is int
            and record['credential_version'] == c.credential_version and
            (bool(m.upstream_version) or (type(record.get('catalog_success_us')) is int
                                          and record['catalog_success_us'] == c.catalog_success_us)))


def _verified(c, m, capability):
    if capability not in _PROBE_CAPABILITIES or not isinstance(m.verified_capabilities, dict):
        return False
    record = m.verified_capabilities.get(capability)
    if not _current_binding(c, m, record) or record.get('status') != 'verified':
        return False
    try:
        stamp = datetime.fromisoformat(record['verified_at'])
        if stamp.tzinfo is None:
            return False
        now = utcnow()
        return now - _FRESH_FOR < stamp.astimezone(timezone.utc).replace(tzinfo=None) <= now
    except (KeyError, ValueError, TypeError, OverflowError):
        return False


def _view(m):
    policy = m.access_policy or {}
    return {
        'connection_id': m.connection_id, 'upstream_model_id': m.upstream_model_id,
        'upstream_version': m.upstream_version, 'revision': m.revision, 'state': m.state,
        'verified_capabilities': m.verified_capabilities,
        'allowlist': {key: policy.get(key, []) for key in ('user_ids', 'roles', 'memberships')},
    }


def get_governance(db, connection_id, upstream_model_id, upstream_version):
    c, m = _rows(db, (connection_id, upstream_model_id, upstream_version), lock=False)
    item = _view(m)
    item['current_verified_capabilities'] = (
        sorted(cap for cap in _PROBE_CAPABILITIES if _verified(c, m, cap))
        if m.state != 'retired' and _fresh(c, m) and _unambiguous(db, c, m, lock=False)
        else []
    )
    return item


def _save(db, m):
    m.revision += 1
    db.flush()
    return _view(m)


def transition_model(db, connection_id, upstream_model_id, upstream_version, *, action, expected_revision):
    c, m = _at_revision(db, (connection_id, upstream_model_id, upstream_version), expected_revision)
    if m.state == 'retired':
        raise _conflict()
    if action == 'publish':
        if m.state not in ('verified', 'disabled') or not _fresh(c, m) or not _verified(c, m, 'text') or not _unambiguous(db, c, m):
            raise _conflict()
        m.state = 'published'
    elif action == 'unpublish' and m.state == 'published':
        m.state = 'verified' if _fresh(c, m) and _verified(c, m, 'text') else 'degraded'
    elif action == 'disable' and m.state != 'disabled':
        m.state = 'disabled'
    elif action == 'retire':
        m.state = 'retired'
        m.access_policy = None
    elif action in ('unpublish', 'disable'):
        raise _conflict()
    else:
        raise ApiError(400, 40001, '模型状态操作无效')
    return _save(db, m)


def _allowlist(values, maximum, valid):
    if not isinstance(values, list) or len(values) > maximum or not all(valid(item) for item in values):
        raise ApiError(400, 40001, '模型授权名单无效')
    if len(set(values)) != len(values):
        raise ApiError(400, 40001, '模型授权名单重复')
    return sorted(values)


def replace_access(db, connection_id, upstream_model_id, upstream_version, *, expected_revision, user_ids,
                   roles, memberships):
    user_ids = _allowlist(user_ids, _MAX_USERS, lambda v: type(v) is int and 1 <= v <= 2**31 - 1)
    roles = _allowlist(roles, len(_ROLES), lambda v: isinstance(v, str) and v in _ROLES)
    memberships = _allowlist(memberships, len(_MEMBERSHIPS), lambda v: isinstance(v, str) and v in _MEMBERSHIPS)
    c, m = _at_revision(db, (connection_id, upstream_model_id, upstream_version), expected_revision)
    if m.state == 'retired':
        raise _conflict()
    if user_ids and set(db.scalars(select(User.id).where(User.id.in_(user_ids), User.status == 'active'))) != set(user_ids):
        raise ApiError(400, 40001, '模型授权用户无效')
    m.access_policy = dict(user_ids=user_ids, roles=roles, memberships=memberships,
                           credential_version=c.credential_version, catalog_success_us=c.catalog_success_us)
    return _save(db, m)


def require_model_access(db, connection_id, upstream_model_id, upstream_version, *, user, capability):
    """Authorize in the caller's admission transaction, before cost reservation."""
    denied = ApiError(403, 40301, '当前账号无权使用此模型能力')
    if user is None:
        raise denied
    try:
        c, m = _rows(db, (connection_id, upstream_model_id, upstream_version), lock=True)
    except ApiError as exc:
        if exc.status == 404:
            raise denied from None
        raise
    policy = m.access_policy
    if (m.state != 'published' or not _fresh(c, m) or not _verified(c, m, 'text')
            or not _verified(c, m, capability) or not _current_binding(c, m, policy) or not _unambiguous(db, c, m)):
        raise denied
    account = db.scalar(select(User).where(User.id == user.id, User.status == 'active')
                        .with_for_update().execution_options(populate_existing=True))
    if account is None:
        raise denied
    if not (account.id in policy.get('user_ids', []) or account.role in policy.get('roles', [])
            or ('vip' if is_vip(account) else 'free') in policy.get('memberships', [])):
        raise denied
    return m


def _probe_snapshot(db, identity, expected_revision, *, lock):
    connection_id, upstream_model_id, upstream_version = identity
    c, m = _at_revision(db, identity, expected_revision, lock=lock)
    if m.state == 'retired' or not _fresh(c, m) or not _unambiguous(db, c, m, lock=lock):
        raise _conflict()
    return dict(connection_id=connection_id, upstream_model_id=upstream_model_id, upstream_version=upstream_version,
                revision=m.revision, connection_revision=c.revision, credential_version=c.credential_version,
                catalog_success_us=c.catalog_success_us, declared_context_limit=m.context_limit)


def inspect_probe(db, connection_id, upstream_model_id, upstream_version, *, expected_revision):
    return _probe_snapshot(db, (connection_id, upstream_model_id, upstream_version), expected_revision, lock=False)


def prepare_probe(db, connection_id, upstream_model_id, upstream_version, *, expected_revision):
    return _probe_snapshot(db, (connection_id, upstream_model_id, upstream_version), expected_revision, lock=True)


def record_probe(db, snapshot, *, capability, result):
    identity = (snapshot['connection_id'], snapshot['upstream_model_id'], snapshot['upstream_version'])
    c, m = _at_revision(db, identity, snapshot['revision'])
    if (m.state == 'retired' or not _fresh(c, m) or c.revision != snapshot['connection_revision']
            or c.credential_version != snapshot['credential_version'] or c.catalog_success_us != snapshot['catalog_success_us']):
        raise _conflict()
    if capability not in _PROBE_CAPABILITIES or result.get('status') not in ('verified', 'failed', 'inconclusive'):
        raise ApiError(400, 40001, '能力探测结果无效')
    status = result['status']
    evidence = dict(status=status, credential_version=c.credential_version, catalog_success_us=c.catalog_success_us)
    reason = result.get('reason')
    if status != 'verified':
        evidence['reason'] = reason if isinstance(reason, str) and reason in _PROBE_REASONS else 'invalid_response'
    if status == 'verified':
        evidence['verified_at'] = iso(utcnow())
    for key in ('prompt_tokens', 'completion_tokens'):
        count = result.get(key)
        if count is not None and (type(count) is not int or not 0 <= count <= 2**31 - 1):
            raise ApiError(400, 40001, '能力探测用量无效')
        evidence[key] = count
    m.verified_capabilities = {**m.verified_capabilities, capability: evidence}
    if m.state == 'disabled':
        return _save(db, m)
    if _verified(c, m, 'text'):
        if m.state != 'published':
            m.state = 'verified'
    elif m.state != 'discovered' or capability == 'text':
        m.state = 'degraded'
    return _save(db, m)
