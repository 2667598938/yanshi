from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from queue import Queue
from threading import Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from psycopg import sql

from test_challenges import service
from test_registration import confirmation_fixture
from backend import sessions as session_module
from backend.api import create_app
from backend.challenges import Rejected
from backend.database import transaction
from backend.sessions import Sessions


ORIGIN = 'https://yanshi.invalid'
LOGIN_PATH = '/api/v1/auth/login'
SESSION_PATH = '/api/v1/me/sessions'


@pytest.fixture
def registered(service):
    registration, intent, payload, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], payload, 'confirm', kdf)
    challenges, clock, _ = service
    sessions = Sessions(challenges.secrets, kdf, challenges.clock)
    credentials = {'identifier': 'Student@example.invalid', 'password': payload['new_password']}
    return registration, sessions, clock, credentials


def test_t33_otp_login_is_disabled_and_mixed_payload_is_rejected(service, registered):
    registration, _, _, credentials = registered
    with transaction() as conn:
        accounts_before = conn.execute('SELECT id, xmin::text AS version FROM accounts').fetchall()
        intents_before = conn.execute('SELECT id, status FROM registration_intents').fetchall()
        password_before = conn.execute('SELECT id, revision, xmin::text AS version FROM auth_credentials').fetchall()
    with TestClient(create_app(service[0], registration, ORIGIN), base_url=ORIGIN) as client:
        ticket = {'verification_ticket': 'A' * 43}
        for payload, status, code in [
            (ticket, 503, 'FEATURE_NOT_READY'),
            ({**credentials, **ticket}, 422, 'VALIDATION_FAILED'),
            ({}, 422, 'VALIDATION_FAILED'),
        ]:
            response = client.post(LOGIN_PATH, headers={'Origin': ORIGIN}, json=payload)
            assert response.status_code == status
            assert response.json()['code'] == code
            assert response.headers['content-type'] == 'application/problem+json'
            assert not response.headers.get_list('set-cookie')
    with transaction() as conn:
        assert conn.execute('SELECT id, xmin::text AS version FROM accounts').fetchall() == accounts_before
        assert conn.execute('SELECT id, status FROM registration_intents').fetchall() == intents_before
        assert conn.execute('SELECT id, revision, xmin::text AS version FROM auth_credentials').fetchall() == password_before
        for table in ('devices', 'auth_sessions', 'refresh_credentials', 'access_credentials'):
            assert conn.execute(f'SELECT count(*) AS n FROM {table}').fetchone()['n'] == 0


def test_t40_access_and_idle_deadlines_are_inclusive(registered):
    _, sessions, clock, credentials = registered
    started = clock[0]
    access, _, _ = sessions.login(**credentials)
    active, refresh, csrf = sessions.login(**credentials)
    _, idle_refresh, idle_csrf = sessions.login(**credentials)
    clock[0] = started + timedelta(seconds=600, milliseconds=-1)
    assert sessions.list(access['access_token'])['items']
    clock[0] = started + timedelta(seconds=600)
    with pytest.raises(Rejected, match='AUTH_REQUIRED'):
        sessions.list(access['access_token'])

    clock[0] = started + timedelta(days=7, milliseconds=-1)
    refreshed, _, _ = sessions.refresh(refresh, csrf, csrf)
    assert refreshed['session_id'] == active['session_id']
    clock[0] = started + timedelta(days=7)
    with pytest.raises(Rejected, match='AUTH_REQUIRED'):
        sessions.refresh(idle_refresh, idle_csrf, idle_csrf)


def test_t40_refresh_does_not_extend_absolute_deadline(registered):
    _, sessions, clock, credentials = registered
    started = clock[0]
    initial, refresh, csrf = sessions.login(**credentials)
    for day in (6, 12, 18, 24):
        clock[0] = started + timedelta(days=day)
        _, refresh, csrf = sessions.refresh(refresh, csrf, csrf)

    deadline = started + timedelta(days=30)
    clock[0] = deadline - timedelta(milliseconds=1)
    refreshed, refresh, csrf = sessions.refresh(refresh, csrf, csrf)
    assert refreshed['session_id'] == initial['session_id']
    assert refreshed['expires_at'] == deadline.isoformat()
    with transaction() as conn:
        row = conn.execute('SELECT expires_at FROM auth_sessions WHERE id=%s',
                           (initial['session_id'],)).fetchone()
        assert row['expires_at'] == deadline

    clock[0] = deadline
    with pytest.raises(Rejected, match='AUTH_REQUIRED'):
        sessions.refresh(refresh, csrf, csrf)


def run_under_contended_principal(monkeypatch, record_property, first, second):
    """Hold the first operation before commit and observe the second blocking in PostgreSQL."""
    arrived = Queue()
    before_commit = Event()
    commit = Event()

    @contextmanager
    def observed_transaction():
        with transaction() as conn:
            pid = conn.info.backend_pid
            leader = not before_commit.is_set()
            arrived.put(pid)
            yield conn
            if leader:
                before_commit.set()
                assert commit.wait(timeout=10)

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=2) as pool:
        patch.setattr(session_module, 'transaction', observed_transaction)
        leader = pool.submit(first)
        try:
            first_pid = arrived.get(timeout=8)
            assert before_commit.wait(timeout=8)
            follower = pool.submit(second)
            second_pid = arrived.get(timeout=8)
            assert first_pid != second_pid
            deadline = monotonic() + 5
            with transaction() as conn:
                while first_pid not in conn.execute(
                    'SELECT pg_blocking_pids(%s) AS blockers', (second_pid,)
                ).fetchone()['blockers']:
                    assert monotonic() < deadline, 'Second transaction did not wait on the principal guard'
                    sleep(0.01)
            record_property('postgres_backend_pids', f'{first_pid},{second_pid}')
        finally:
            commit.set()
        return leader.result(timeout=10), follower.result(timeout=10)


@pytest.mark.parametrize('first', ['refresh', 'revoke'])
def test_t44_refresh_and_revocation_serialize_on_principal(registered, monkeypatch, record_property, first):
    _, sessions, _, credentials = registered
    target, refresh, csrf = sessions.login(**credentials)
    other, _, _ = sessions.login(**credentials)

    def rotate():
        try:
            return sessions.refresh(refresh, csrf, csrf)[0]
        except Rejected as denied:
            assert (denied.status, denied.code) == (401, 'AUTH_REQUIRED')
            return None

    def revoke():
        return sessions.revoke(other['access_token'], target['session_id'], '0', 't44')

    if first == 'refresh':
        rotated, revoked = run_under_contended_principal(monkeypatch, record_property, rotate, revoke)
        assert rotated and rotated['session_id'] == target['session_id']
        with pytest.raises(Rejected, match='AUTH_REQUIRED'):
            sessions.list(rotated['access_token'])
    else:
        revoked, rotated = run_under_contended_principal(monkeypatch, record_property, revoke, rotate)
        assert rotated is None
    assert revoked['data']['revoked'] is True
    with pytest.raises(Rejected, match='AUTH_REQUIRED'):
        sessions.list(target['access_token'])
    assert sessions.list(other['access_token'])['items']
    with transaction() as conn:
        for table in ('access_credentials', 'refresh_credentials'):
            assert conn.execute(
                f'SELECT count(*) AS n FROM {table} WHERE session_id=%s AND revoked_at IS NULL',
                (target['session_id'],),
            ).fetchone()['n'] == 0


@pytest.mark.parametrize('operation', ['list', 'revoke'])
def test_t45_waiting_session_operation_observes_committed_revocation(
    registered, monkeypatch, record_property, operation,
):
    _, sessions, _, credentials = registered
    target, _, _ = sessions.login(**credentials)
    other, _, _ = sessions.login(**credentials)
    assert sessions.list(target['access_token'])['items']

    def access():
        try:
            if operation == 'list':
                return sessions.list(target['access_token'])
            return sessions.revoke(target['access_token'], other['session_id'], '0', 't45-other')
        except Rejected as denied:
            assert (denied.status, denied.code) == (401, 'AUTH_REQUIRED')
            return None

    revoked, result = run_under_contended_principal(
        monkeypatch, record_property,
        lambda: sessions.revoke(target['access_token'], target['session_id'], '0', 't45'), access,
    )
    assert revoked['data']['revoked'] is True
    assert result is None
    with transaction() as conn:
        assert conn.execute("SELECT count(*) AS n FROM domain_outbox WHERE event_type='SessionRevoked'").fetchone()['n'] == 1
    assert sessions.list(other['access_token'])['items']


@pytest.fixture
def t45_synthetic_object():
    table = sql.Identifier('yanshi_a1', f't45_object_{uuid4().hex}')
    with transaction() as conn:
        conn.execute(sql.SQL('CREATE TABLE {} (principal_id uuid PRIMARY KEY, version integer NOT NULL)').format(table))
    try:
        yield table
    finally:
        with transaction() as conn:
            conn.execute(sql.SQL('DROP TABLE {}').format(table))


def test_t45_synthetic_object_rechecks_authorization_before_output(
    service, registered, t45_synthetic_object, monkeypatch, record_property,
):
    registration, sessions, _, credentials = registered
    stale, _, _ = sessions.login(**credentials)
    survivor, _, _ = sessions.login(**credentials)
    stale_headers = {'Authorization': 'Bearer ' + stale['access_token'], 'Origin': ORIGIN}
    survivor_headers = {'Authorization': 'Bearer ' + survivor['access_token'], 'Origin': ORIGIN}
    table = t45_synthetic_object
    with transaction() as conn:
        principal_id = conn.execute(
            'SELECT principal_id FROM auth_sessions WHERE id = %s', (stale['session_id'],),
        ).fetchone()['principal_id']
        conn.execute(sql.SQL('INSERT INTO {} VALUES (%s, 0)').format(table), (principal_id,))

    app = create_app(service[0], registration, ORIGIN)
    path = '/__test__/t45-protected-object'
    read_prepared = Queue()
    allow_output_check = Event()
    output_pids, revoke_pids, write_pids = [], [], []

    def probe_token(request):
        scheme, _, token = request.headers.get('Authorization', '').partition(' ')
        assert scheme == 'Bearer' and token, 'T45 fixture must supply a bearer credential'
        return token

    @app.get(path)
    def read_object(request: Request):
        token = probe_token(request)
        with transaction() as conn:
            principal, session, _ = sessions._access(conn, token)
            prepared = conn.execute(
                sql.SQL('SELECT version FROM {} WHERE principal_id = %s').format(table), (principal['id'],),
            ).fetchone()
            read_pid = conn.info.backend_pid
        if str(session['id']) == stale['session_id']:
            read_prepared.put((read_pid, prepared['version']))
            assert allow_output_check.wait(timeout=10)
        with transaction() as conn:
            output_pids.append(conn.info.backend_pid)
            sessions._access(conn, token)
            return prepared

    @app.post(path)
    def update_object(request: Request):
        with transaction() as conn:
            write_pids.append(conn.info.backend_pid)
            principal, _, _ = sessions._access(conn, probe_token(request))
            return conn.execute(
                sql.SQL('UPDATE {} SET version = version + 1 WHERE principal_id = %s RETURNING version')
                .format(table),
                (principal['id'],),
            ).fetchone()

    @contextmanager
    def observe_revoke():
        with transaction() as conn:
            pid = conn.info.backend_pid
            yield conn
        revoke_pids.append(pid)

    with TestClient(app, base_url=ORIGIN) as client, ThreadPoolExecutor(max_workers=1) as pool:
        assert client.get(path, headers=survivor_headers).json() == {'version': 0}
        assert client.post(path, headers=survivor_headers, json={}).json() == {'version': 1}
        output_pids.clear()
        write_pids.clear()
        pending = pool.submit(client.get, path, headers=stale_headers)
        try:
            read_pid, prepared_version = read_prepared.get(timeout=8)
            assert prepared_version == 1
            with monkeypatch.context() as patch:
                patch.setattr(session_module, 'transaction', observe_revoke)
                revoked = client.post(
                    f"{SESSION_PATH}/{stale['session_id']}/revoke",
                    headers={**survivor_headers, 'Idempotency-Key': 't45-probe-revoke'},
                    json={'expected_revision': '0'},
                )
            assert revoked.status_code == 200 and revoked.json()['data']['revoked'] is True
            with transaction() as conn:
                assert conn.execute(
                    'SELECT status FROM auth_sessions WHERE id = %s', (stale['session_id'],),
                ).fetchone()['status'] == 'revoked'
        finally:
            allow_output_check.set()
        denied_read = pending.result(timeout=10)
        denied_write = client.post(path, headers=stale_headers, json={})
        for denied in (denied_read, denied_write):
            assert (denied.status_code, denied.json()['code']) == (401, 'AUTH_REQUIRED')
            assert 'version' not in denied.json()
        assert client.get(path, headers=survivor_headers).json() == {'version': 1}

    with transaction() as conn:
        assert conn.execute(sql.SQL('SELECT version FROM {}').format(table)).fetchall() == [{'version': 1}]
    revoke_pid, = revoke_pids
    write_pid, = write_pids
    output_pid, _ = output_pids
    assert len({read_pid, revoke_pid, output_pid, write_pid}) == 4
    record_property('postgres_backend_pids', f'{read_pid},{revoke_pid},{output_pid},{write_pid}')
    print(f'T45 PostgreSQL PIDs: read={read_pid}, revoke={revoke_pid}, output={output_pid}, write={write_pid}')
    print('T45 sequence: read prepared, revoke committed, output recheck denied, write denied; version stayed 1')


def test_t47_private_sessions_require_auth_and_owner_surface_is_closed(service, registered):
    registration, _, _, credentials = registered
    with TestClient(create_app(service[0], registration, ORIGIN), base_url=ORIGIN) as client:
        login = client.post(LOGIN_PATH, headers={'Origin': ORIGIN}, json=credentials)
        assert login.status_code == 200
        access = {'Authorization': 'Bearer ' + login.json()['access_token']}
        assert client.get(SESSION_PATH, headers=access).json()['items']
        anon = client.get(SESSION_PATH)
        assert anon.status_code == 401 and anon.json()['code'] == 'AUTH_REQUIRED'
        assert 'items' not in anon.json()
        owner = client.post('/api/v1/owner/auth/login', headers={'Origin': ORIGIN, **access}, json={})
        assert owner.status_code == 404
        assert set(owner.json()) == {'detail'}
        assert not owner.headers.get_list('set-cookie')
