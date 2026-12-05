from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.errors import ApiError
from app.models import AIPlatformConnection as Connection, AIPlatformModel as Model, User
from app.services import ai_model_governance as gov
from app.time import utcnow


ALIAS = ('platform', 'moving', '')
PINNED = ('platform', 'shared', 'v1')


@pytest.fixture
def store(tmp_path):
    engine = create_engine('sqlite:///' + (tmp_path / 'policy.db').as_posix())
    for table in (Connection.__table__, Model.__table__, User.__table__):
        table.create(engine)
    factory = sessionmaker(engine)
    with factory.begin() as db:
        db.add(Connection(connection_id='platform', provider_id='fixture', endpoint='https://example.invalid',
                          display_name='test', enabled=True, key_cipher='fixture', key_mask='***',
                          key_fingerprint='fixture', catalog_success_us=12345, catalog_credential_version=1,
                          catalog_success_at=utcnow(), health_status='catalog_ok'))
        for cid, mid, ver in (ALIAS, PINNED):
            db.add(Model(connection_id=cid, upstream_model_id=mid, upstream_version=ver, last_seen_at=utcnow(),
                         last_seen_us=12345, declared_capabilities={'text': True}))
        for n in (1, 2):
            db.add(User(id=n, email=f'{n}@test.invalid', nickname=str(n), password_hash='unused'))
    yield factory
    engine.dispose()


def probe(db, key, rev, capability='text', status='verified', **extras):
    snapshot = gov.prepare_probe(db, *key, expected_revision=rev)
    return gov.record_probe(db, snapshot, capability=capability, result={'status': status, **extras})


def publish(db, key):
    probe(db, key, 1)
    return gov.transition_model(db, *key, action='publish', expected_revision=2)


def grant(db, key, rev, **allow):
    return gov.replace_access(db, *key, expected_revision=rev, **({'user_ids': [], 'roles': [],
                              'memberships': []} | allow))


def admit(db, key=PINNED, uid=1, capability='text'):
    return gov.require_model_access(db, *key, user=db.get(User, uid), capability=capability)


def test_lifecycle_and_untrusted_capability_claims(store):
    with store.begin() as db:
        row = db.get(Model, PINNED)
        row.verified_capabilities = {'text': {'verified': True}}
        with pytest.raises(ApiError):
            gov.transition_model(db, *PINNED, action='publish', expected_revision=1)
        assert probe(db, PINNED, 1, 'vision')['state'] == 'discovered'
        assert probe(db, PINNED, 2)['state'] == 'verified'
        assert gov.transition_model(db, *PINNED, action='publish', expected_revision=3)['state'] == 'published'
        with pytest.raises(ApiError):
            admit(db)
        grant(db, PINNED, 4, user_ids=[1])
        assert admit(db, capability='vision').state == 'published'
        with pytest.raises(ApiError):
            admit(db, uid=2)
        with pytest.raises(ApiError):
            admit(db, capability='cache')
        failed = probe(db, PINNED, 5, 'vision', 'inconclusive', reason='raw secrets')
        assert failed['verified_capabilities']['vision']['reason'] == 'invalid_response'
        with pytest.raises(ApiError):
            admit(db, capability='vision')
        assert admit(db).state == 'published'
        assert gov.transition_model(db, *PINNED, action='unpublish', expected_revision=6)['state'] == 'verified'
        gov.transition_model(db, *PINNED, action='disable', expected_revision=7)
        assert probe(db, PINNED, 8)['state'] == 'disabled'
        with pytest.raises(ApiError):
            admit(db)
        assert gov.transition_model(db, *PINNED, action='retire', expected_revision=9)['state'] == 'retired'
        for op in ('publish', 'disable', 'unpublish', 'retire'):
            with pytest.raises(ApiError):
                gov.transition_model(db, *PINNED, action=op, expected_revision=10)
        with pytest.raises(ApiError):
            probe(db, PINNED, 10)


@pytest.mark.parametrize('mutation', ['disable', 'stale', 'credential', 'missing', 'failure'])
def test_admission_and_inflight_probe_recheck_connection(store, mutation):
    with store.begin() as db:
        publish(db, PINNED)
        grant(db, PINNED, 3, roles=['member'])
        snapshot = gov.inspect_probe(db, *PINNED, expected_revision=4)
    with store.begin() as db:
        c = db.get(Connection, 'platform')
        if mutation == 'disable':
            c.enabled = False
        elif mutation == 'stale':
            c.catalog_success_at = utcnow() - timedelta(hours=25)
        elif mutation == 'credential':
            c.credential_version = 2
        elif mutation == 'missing':
            c.catalog_success_us += 1
        else:
            c.health_status = 'catalog_error'
    with store.begin() as db:
        with pytest.raises(ApiError):
            admit(db)
        with pytest.raises(ApiError) as conflict:
            gov.record_probe(db, snapshot, capability='text', result={'status': 'verified'})
        assert conflict.value.status == 409


@pytest.mark.parametrize('key,rotate', [(ALIAS, False), (PINNED, True)])
def test_changed_alias_or_credential_requires_fresh_evidence_and_grants(store, key, rotate):
    with store.begin() as db:
        publish(db, key)
        grant(db, key, 3, memberships=['free'])
        assert admit(db, key)
        c, m = db.get(Connection, 'platform'), db.get(Model, key)
        c.catalog_success_us = m.last_seen_us = 12346
        if rotate:
            c.credential_version = c.catalog_credential_version = 2
        with pytest.raises(ApiError):
            admit(db, key)
        probe(db, key, 4)
        with pytest.raises(ApiError):
            admit(db, key)
        grant(db, key, 5, memberships=['free'])
        assert admit(db, key)


def test_membership_revocation_account_state_and_evidence_expiry(store):
    with store.begin() as db:
        publish(db, PINNED)
        grant(db, PINNED, 3, memberships=['vip'])
        user = db.get(User, 1)
        user.vip_until = utcnow() + timedelta(days=1)
        assert admit(db)
        user.vip_until = utcnow() - timedelta(days=1)
        with pytest.raises(ApiError):
            admit(db)
        user.vip_permanent = True
        user.status = 'banned'
        with pytest.raises(ApiError):
            admit(db)
        user.status = 'active'
        assert admit(db)
        model = db.get(Model, PINNED)
        record = dict(model.verified_capabilities['text'])
        for stamp in ('broken', (utcnow() - timedelta(hours=25)).isoformat() + 'Z',
                      (utcnow() + timedelta(hours=1)).isoformat() + 'Z'):
            model.verified_capabilities = {'text': {**record, 'verified_at': stamp}}
            with pytest.raises(ApiError):
                admit(db)


def test_access_edits_are_bounded_and_compare_and_swap(store):
    def grant_role(_):
        with store.begin() as db:
            try:
                return grant(db, PINNED, 1, roles=['member'])['revision']
            except ApiError as exc:
                return exc.status

    with ThreadPoolExecutor(2) as executor:
        assert sorted(executor.map(grant_role, range(2))) == [2, 409]
    with store.begin() as db:
        for invalid in ({'user_ids': [True]}, {'user_ids': [999]}, {'user_ids': [1] * 201},
                        {'memberships': ['VIP']}, {'roles': ['member', 'member']}, {'roles': ['*']}):
            with pytest.raises(ApiError):
                grant(db, PINNED, 2, **invalid)
        assert gov.get_governance(db, *PINNED)['revision'] == 2


def test_two_live_revisions_under_same_wire_model_id_are_ambiguous(store):
    with store.begin() as db:
        publish(db, PINNED)
        grant(db, PINNED, 3, user_ids=[1])
        db.add(Model(connection_id=PINNED[0], upstream_model_id=PINNED[1], upstream_version='v2',
                     last_seen_us=12345, last_seen_at=utcnow()))
        with pytest.raises(ApiError):
            admit(db)
        with pytest.raises(ApiError):
            gov.prepare_probe(db, *PINNED, expected_revision=4)
