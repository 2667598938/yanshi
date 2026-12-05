"""Owner-managed platform AI connections. The caller authorizes, audits and commits."""
from dataclasses import dataclass, field
from uuid import uuid4

from sqlalchemy import select, update

from ..errors import ApiError
from ..models import AIPlatformConnection
from ..serializers import iso
from ..time import utcnow
from . import ai_key, ai_providers


Connection = AIPlatformConnection
_PUBLIC_FIELDS = (
    Connection.connection_id, Connection.provider_id, Connection.endpoint, Connection.display_name,
    Connection.enabled, Connection.revision, Connection.credential_version, Connection.key_mask,
    Connection.key_fingerprint, Connection.health_status, Connection.created_at, Connection.updated_at,
)


def _view(row):
    result = dict(row)
    result['created_at'] = iso(result['created_at'])
    result['updated_at'] = iso(result['updated_at'])
    return result


def _not_found():
    return ApiError(404, 40401, '平台连接不存在')


def _stale():
    return ApiError(409, 40901, '平台连接已更新，请刷新后重试')


def _name(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 80:
        raise ApiError(400, 40001, '连接名称须为 1 至 80 个字符')
    return value.strip()


def _credential_fields(settings, app_secret, connection_id, generation, api_key):
    if not isinstance(api_key, str) or not api_key.strip() or len(api_key) > 4096:
        raise ApiError(400, 40001, '请填写有效的平台凭据')
    secret = api_key.strip()
    binding = dict(scope='platform', connection_id=connection_id, generation=generation)
    return {
        'credential_version': generation,
        'key_cipher': ai_key.encrypt_credential(settings, app_secret, secret, **binding),
        'key_mask': ai_key.mask(secret),
        'key_fingerprint': ai_key.credential_fingerprint(settings, app_secret, secret, **binding),
        'health_status': 'untested',
    }


def list_connections(db):
    rows = db.execute(select(*_PUBLIC_FIELDS).order_by(Connection.created_at, Connection.connection_id))
    return [_view(row) for row in rows.mappings()]


def get_connection(db, connection_id):
    statement = select(*_PUBLIC_FIELDS).where(Connection.connection_id == connection_id)
    row = db.execute(statement).mappings().one_or_none()
    if row is None:
        raise _not_found()
    return _view(row)


def create_connection(db, settings, app_secret, *, provider_id, endpoint, display_name, api_key):
    destination = ai_providers.platform_endpoint(provider_id, endpoint)
    name = _name(display_name)
    connection_id = str(uuid4())
    fields = _credential_fields(settings, app_secret, connection_id, 1, api_key)
    db.add(Connection(connection_id=connection_id, provider_id=provider_id, endpoint=destination,
                      display_name=name, enabled=False, revision=1, **fields))
    db.flush()
    return get_connection(db, connection_id)


def _current(db, connection_id, expected_revision):
    if type(expected_revision) is not int or expected_revision < 1:
        raise ApiError(400, 40001, '需要有效的连接版本')
    current = get_connection(db, connection_id)
    if current['revision'] != expected_revision:
        raise _stale()
    return current


def _apply(db, connection_id, expected_revision, changes):
    values = dict(changes, revision=expected_revision + 1, updated_at=utcnow()) if changes else {
        'revision': expected_revision,
    }
    statement = update(Connection).where(
        Connection.connection_id == connection_id, Connection.revision == expected_revision
    ).values(**values)
    if db.execute(statement).rowcount != 1:
        raise _stale()
    db.flush()
    return get_connection(db, connection_id)


def update_connection(db, connection_id, *, expected_revision, display_name=None, enabled=None):
    current = _current(db, connection_id, expected_revision)
    changes = {}
    if display_name is not None:
        name = _name(display_name)
        if name != current['display_name']:
            changes['display_name'] = name
    if enabled is not None:
        if type(enabled) is not bool:
            raise ApiError(400, 40001, '启用状态无效')
        if enabled:
            ai_providers.platform_endpoint(current['provider_id'], current['endpoint'])
        if enabled != current['enabled']:
            changes['enabled'] = enabled
    return _apply(db, connection_id, expected_revision, changes)


def disable_connection(db, connection_id, *, expected_revision):
    return update_connection(db, connection_id, expected_revision=expected_revision, enabled=False)


def rotate_credential(db, settings, app_secret, connection_id, *, expected_revision, api_key):
    current = _current(db, connection_id, expected_revision)
    fields = _credential_fields(settings, app_secret, connection_id, current['credential_version'] + 1, api_key)
    return _apply(db, connection_id, expected_revision, fields)


@dataclass(frozen=True)
class ExecutionConnection:
    connection_id: str
    provider_id: str
    endpoint: str
    revision: int
    credential_version: int
    api_key: str = field(repr=False)


def connection_for_execution(db, settings, app_secret, connection_id):
    statement = select(Connection.provider_id, Connection.endpoint, Connection.enabled,
                       Connection.key_cipher, Connection.credential_version,
                       Connection.revision).where(Connection.connection_id == connection_id)
    row = db.execute(statement).one_or_none()
    if row is None:
        raise _not_found()
    if not row.enabled:
        raise ApiError(403, 40301, '平台连接已停用')
    endpoint = ai_providers.platform_endpoint(row.provider_id, row.endpoint)
    api_key = ai_key.decrypt_credential(settings, app_secret, row.key_cipher, scope='platform',
                                       connection_id=connection_id, generation=row.credential_version)
    return ExecutionConnection(connection_id, row.provider_id, endpoint, row.revision,
                               row.credential_version, api_key)


def require_current_execution(db, connection):
    statement = select(Connection.connection_id).where(
        Connection.connection_id == connection.connection_id,
        Connection.enabled.is_(True),
        Connection.revision == connection.revision,
        Connection.credential_version == connection.credential_version,
    )
    if db.scalar(statement) is None:
        raise _stale()


def decrypt_for_execution(db, settings, app_secret, connection_id):
    return connection_for_execution(db, settings, app_secret, connection_id).api_key
