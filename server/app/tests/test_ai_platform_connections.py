import re

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.errors import ApiError
from app.models import AIPlatformConnection
from app.services import ai_key, ai_platform_connections as connections


PROVIDER = 'deepseek'
ENDPOINT = 'https://api.deepseek.com/v1'
SECRET = 'platform-demo-credential-1'
REPLACEMENT = 'platform-demo-credential-2'
JWT = 'fixture-jwt-value-' * 3


@pytest.fixture
def store(tmp_path):
    engine = create_engine('sqlite:///' + (tmp_path / 'connections.db').as_posix())
    AIPlatformConnection.__table__.create(engine)
    factory = sessionmaker(engine)
    cfg = Settings(_env_file=None, environment='production', jwt_secret=JWT,
                   ai_key_enc_secret='independent-platform-fixture-' * 2,
                   ai_key_enc_version='1', ai_key_enc_previous={})
    yield factory, cfg
    engine.dispose()


def create(db, cfg):
    return connections.create_connection(db, cfg, JWT, provider_id=PROVIDER, endpoint=ENDPOINT,
                                         display_name='平台演示连接', api_key=SECRET)


def test_masked_reads_and_disabled_default(store, monkeypatch):
    factory, cfg = store
    with factory() as db:
        initial = create(db, cfg)
        cid = initial['connection_id']
        assert initial['revision'] == initial['credential_version'] == 1
        assert initial['enabled'] is False and initial['health_status'] == 'untested'
        assert SECRET not in str(initial)
        assert re.fullmatch(r'[a-f0-9]{24}', initial['key_fingerprint'])
        assert initial['key_mask'] == ai_key.mask(SECRET)
        assert 'key_cipher' not in initial
        cipher = db.scalar(select(AIPlatformConnection.key_cipher))
        assert cipher.startswith('v2.1.') and SECRET not in cipher
        monkeypatch.setattr(ai_key, 'decrypt_credential', lambda *a, **k: pytest.fail('unexpected decryption'))
        assert connections.get_connection(db, cid) == initial
        assert connections.list_connections(db) == [initial]
        with pytest.raises(ApiError) as disabled:
            connections.decrypt_for_execution(db, cfg, JWT, cid)
        assert disabled.value.status == 403
        db.rollback()
    with factory() as db:
        assert connections.list_connections(db) == []


def test_rotate_disable_and_stale_updates(store):
    factory, cfg = store
    with factory() as db:
        initial = create(db, cfg)
        cid = initial['connection_id']
        enabled = connections.update_connection(db, cid, expected_revision=1, enabled=True, display_name='启用')
        assert enabled['revision'] == 2 and enabled['credential_version'] == 1
        db.commit()
    with factory() as db:
        assert connections.decrypt_for_execution(db, cfg, JWT, cid) == SECRET
        with pytest.raises(ApiError) as stale:
            connections.rotate_credential(db, cfg, JWT, cid, expected_revision=1, api_key=REPLACEMENT)
        assert stale.value.status == 409
        rotated = connections.rotate_credential(db, cfg, JWT, cid, expected_revision=2, api_key=REPLACEMENT)
        assert rotated['revision'] == 3 and rotated['credential_version'] == 2
        assert rotated['key_fingerprint'] != initial['key_fingerprint']
        assert connections.decrypt_for_execution(db, cfg, JWT, cid) == REPLACEMENT
        repeated = connections.rotate_credential(db, cfg, JWT, cid, expected_revision=3, api_key=REPLACEMENT)
        assert repeated['credential_version'] == 3 and repeated['revision'] == 4
        db.commit()
    with factory() as db:
        disabled = connections.disable_connection(db, cid, expected_revision=4)
        assert disabled['enabled'] is False and disabled['revision'] == 5
        assert connections.disable_connection(db, cid, expected_revision=5) == disabled
        with pytest.raises(ApiError) as stale:
            connections.disable_connection(db, cid, expected_revision=4)
        assert stale.value.status == 409
        db.commit()
    with factory() as db:
        with pytest.raises(ApiError) as blocked:
            connections.decrypt_for_execution(db, cfg, JWT, cid)
        assert blocked.value.status == 403


def test_revision_conflict_preserves_winning_change(store, monkeypatch):
    factory, cfg = store
    with factory() as db:
        cid = create(db, cfg)['connection_id']
        db.commit()
    # Place the other transaction's commit between the losing request's read and UPDATE.
    read_current = connections._current

    def concurrent_change(db, connection_id, expected_revision):
        initial = read_current(db, connection_id, expected_revision)
        with factory() as first:
            monkeypatch.setattr(connections, '_current', read_current)
            connections.update_connection(first, cid, expected_revision=1, display_name='已修改')
            first.commit()
        return initial

    with factory() as second:
        monkeypatch.setattr(connections, '_current', concurrent_change)
        with pytest.raises(ApiError) as stale:
            connections.update_connection(second, cid, expected_revision=1, enabled=True)
        assert stale.value.status == 409
        second.rollback()
        current = connections.get_connection(second, cid)
        assert current['display_name'] == '已修改' and current['enabled'] is False


def test_registry_required_and_connection_fingerprints_are_separate(store):
    factory, cfg = store
    with factory() as db:
        first, second = create(db, cfg), create(db, cfg)
        assert first['key_fingerprint'] != second['key_fingerprint']
        assert first['connection_id'] != second['connection_id']
        with pytest.raises(ApiError):
            connections.create_connection(db, cfg, JWT, provider_id='unregistered', endpoint=ENDPOINT,
                                          display_name='未知服务商', api_key=SECRET)
        assert len(connections.list_connections(db)) == 2
