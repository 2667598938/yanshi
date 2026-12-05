from datetime import timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.errors import ApiError
from app.models import AIPlatformConnection as Connection, AIPlatformModel as Model
from app.services import ai_model_registry as registry, ai_platform_connections as connections
from app.time import utcnow


@pytest.fixture
def store(tmp_path):
    engine = create_engine('sqlite:///' + (tmp_path / 'catalog.db').as_posix())
    Connection.__table__.create(engine)
    Model.__table__.create(engine)
    factory = sessionmaker(engine)
    with factory.begin() as db:
        for cid in ('first', 'second'):
            db.add(Connection(connection_id=cid, provider_id='deepseek', endpoint='https://api.deepseek.com/v1',
                              display_name=cid, enabled=True, key_cipher='fixture', key_mask='***',
                              key_fingerprint='fixture'))
    yield factory
    engine.dispose()


def refresh(db, started, *, cid='first', revision=1, credential=1, **outcome):
    return registry.save_refresh(db, cid, expected_revision=revision, credential_version=credential,
                                 started_at=started, **outcome)


def test_discovery_is_scoped_and_preserves_states_and_verification(store):
    start = utcnow()
    initial = [
        {'upstream_model_id': 'alpha', 'declared_capabilities': {'vision': True}, 'context_limit': 8192},
        {'upstream_model_id': 'alpha', 'upstream_version': 'v2'},
    ]
    with store.begin() as db:
        assert registry.list_models(db, 'first')['models'] == []
        result = refresh(db, start, models=initial)
        assert result['freshness'] == 'fresh' and result['health_status'] == 'catalog_ok'
        assert result['last_success_at'] and result['last_failure_at'] is None
        first, second = result['models']
        assert first['upstream_version'] == '' and second['upstream_version'] == 'v2'
        assert first['state'] == 'discovered' and first['verified_capabilities'] == {}
        assert first['context_limit'] == 8192 and first['declared_capabilities'] == {'vision': True}
        assert registry.list_models(db, 'second')['models'] == []
        # An independent verification workflow would own these fields.
        model = db.get(Model, ('first', 'alpha', ''))
        model.state, model.verified_capabilities = 'published', {'tools': {'verified': True}}
    with store.begin() as db:
        result = refresh(db, start + timedelta(seconds=1), models=[
            {'upstream_model_id': 'alpha', 'declared_capabilities': {'vision': False}}
        ])
        fresh, missing = result['models']
        assert fresh['state'] == 'published' and fresh['verified_capabilities'] == {'tools': {'verified': True}}
        assert fresh['declared_capabilities'] == {'vision': False} and fresh['context_limit'] is None
        assert missing['freshness'] == 'stale' and missing['state'] == 'discovered'
        other = refresh(db, start, cid='second', models=initial)
        assert len(other['models']) == 2 and other['models'][0]['state'] == 'discovered'


def test_failure_empty_snapshot_and_ttl_keep_previous_rows(store, monkeypatch):
    start = utcnow()
    with store.begin() as db:
        first = refresh(db, start, models=[{'upstream_model_id': 'alpha'}])
        failure = refresh(db, start + timedelta(seconds=1), error_code='AI_RATE_LIMITED')
        assert failure['last_success_at'] == first['last_success_at']
        assert failure['last_failure_at'] and failure['last_error_code'] == 'AI_RATE_LIMITED'
        assert failure['freshness'] == failure['models'][0]['freshness'] == 'stale'
        empty = refresh(db, start + timedelta(seconds=2), models=[])
        assert empty['freshness'] == 'fresh' and empty['models'][0]['freshness'] == 'stale'
        revived = refresh(db, start + timedelta(seconds=3), models=[{'upstream_model_id': 'alpha'}])
        assert revived['models'][0]['freshness'] == 'fresh'
        monkeypatch.setattr(registry, 'utcnow', lambda: start + timedelta(days=2))
        assert registry.list_models(db, 'first')['models'][0]['freshness'] == 'stale'


def test_out_of_order_results_rotation_and_disable_block_writes(store):
    start = utcnow()
    with store.begin() as winner:
        refresh(winner, start, models=[{'upstream_model_id': 'winner'}])
    with store.begin() as late:
        with pytest.raises(ApiError) as conflict:
            refresh(late, start - timedelta(microseconds=1), error_code='AI_NO_QUOTA')
        assert conflict.value.status == 409
        assert registry.list_models(late, 'first')['health_status'] == 'catalog_ok'
        connection = late.get(Connection, 'first')
        connection.revision, connection.credential_version = 2, 2
    with store.begin() as db:
        for revision, credential in [(1, 1), (2, 1)]:
            with pytest.raises(ApiError) as conflict:
                refresh(db, start + timedelta(seconds=1), revision=revision, credential=credential, models=[])
            assert conflict.value.status == 409
        assert registry.list_models(db, 'first')['models'][0]['freshness'] == 'stale'
        connections.disable_connection(db, 'first', expected_revision=2)
        with pytest.raises(ApiError) as disabled:
            refresh(db, start + timedelta(seconds=2), revision=3, credential=2, models=[])
        assert disabled.value.status == 409


def test_bad_or_partial_snapshot_never_changes_valid_catalog(store):
    start = utcnow()
    with store.begin() as db:
        refresh(db, start, models=[{'upstream_model_id': 'existing'}])
        result = refresh(db, start + timedelta(seconds=1), models=[
            {'upstream_model_id': 'new'}, {'upstream_model_id': 'unusable', 'declared_capabilities': {'tools': 1}}
        ])
        assert result['last_error_code'] == 'AI_UPSTREAM_PROTOCOL'
        assert [m['upstream_model_id'] for m in result['models']] == ['existing']
        with pytest.raises(ApiError):
            refresh(db, start + timedelta(seconds=2), error_code='unexpected detail')
    with store() as db:
        refresh(db, start + timedelta(seconds=3), models=[{'upstream_model_id': 'rolled-back'}])
        db.rollback()
        assert db.scalar(select(Connection.health_status).where(Connection.connection_id == 'first')) == 'catalog_error'
        assert db.scalars(select(Model.upstream_model_id)).all() == ['existing']


def test_catalog_pagination_has_independent_connection_metadata(store):
    with store.begin() as db:
        first = refresh(db, utcnow(), models=[{'upstream_model_id': f'm-{n:03}'} for n in reversed(range(202))])
        assert len(first['models']) == first['next_offset'] == 200
        second = registry.list_models(db, 'first', offset=first['next_offset'])
        assert [m['upstream_model_id'] for m in second['models']] == ['m-200', 'm-201']
        assert second['has_more'] is False and second['next_offset'] is None
        empty = registry.list_models(db, 'first', offset=300)
        assert empty['models'] == [] and empty['last_success_at'] == first['last_success_at']
        assert empty['freshness'] == 'fresh'
        with pytest.raises(ApiError):
            registry.list_models(db, 'first', limit=201)
