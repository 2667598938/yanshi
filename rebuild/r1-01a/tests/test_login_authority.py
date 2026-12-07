from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from json import dumps
from statistics import median, quantiles
from threading import Event
from time import perf_counter
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from test_challenges import service
from test_registration import confirmation_fixture
from backend.api import create_app
from backend.challenges import Rejected
from backend.database import transaction
from backend.security import KDFBusy, PasswordKDF
from backend.sessions import LOGIN_KDF_LOCK_NAMESPACE, Sessions


def test_login_kdf_budget_is_shared_across_service_instances(service, monkeypatch, record_property):
    challenges, _, _ = service
    workers = [Sessions(challenges.secrets, PasswordKDF(), challenges.clock) for _ in range(3)]
    entered = [Event(), Event()]
    release = Event()

    def pause_after_verification(worker, ready):
        verify = worker.kdf.verify

        def held_verify(*args):
            result = verify(*args)
            ready.set()
            assert release.wait(10)
            return result

        monkeypatch.setattr(worker.kdf, 'verify', held_verify)

    for worker, ready in zip(workers, entered):
        pause_after_verification(worker, ready)

    def login(worker, number):
        return worker.login(f'worker-{number}@example.invalid', 'synthetic example password')

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(login, worker, number) for number, worker in enumerate(workers[:2])]
        try:
            assert all(ready.wait(10) for ready in entered)
            with transaction() as conn:
                slots = conn.execute(
                    "SELECT pid FROM pg_locks WHERE locktype='advisory' AND classid=%s "
                    "AND database=(SELECT oid FROM pg_database WHERE datname=current_database()) "
                    "AND granted ORDER BY pid", (LOGIN_KDF_LOCK_NAMESPACE,),
                ).fetchall()
                assert len({row['pid'] for row in slots}) == 2
                record_property('postgres_backend_pids', ','.join(str(row['pid']) for row in slots))
            with pytest.raises(KDFBusy):
                login(workers[2], 2)
        finally:
            release.set()
        for attempt in pending:
            with pytest.raises(Rejected) as denied:
                attempt.result(timeout=10)
            assert denied.value.status == 401

    with pytest.raises(Rejected) as denied:
        login(workers[2], 2)
    assert denied.value.status == 401


def test_t32_known_and_unknown_receive_same_failure_budget(service, record_property):
    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'confirm', kdf)
    challenges, clock, inbox = service
    sessions = Sessions(challenges.secrets,kdf,challenges.clock,password_failures_per_window=2)
    for label, email in [('known','Student@example.invalid'), ('unknown','unknown@example.invalid')]:
        start = perf_counter()
        for expected in [401, 401, 429]:
            with pytest.raises(Rejected) as denied:
                sessions.login(email,'another synthetic password')
            assert denied.value.status == expected
        record_property(label + '_elapsed_ms', round((perf_counter()-start)*1000))
    with transaction() as conn:
        assert conn.execute('SELECT count(*) AS n FROM auth_sessions').fetchone()['n'] == 0
    clock[0] += timedelta(minutes=15)
    assert sessions.login('Student@example.invalid',data['new_password'])[0]['session_id']


def test_t32_disabled_principal_receives_generic_denial(service):
    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'confirm', kdf)
    challenges, _, _ = service
    sessions = Sessions(challenges.secrets, kdf, challenges.clock)
    with transaction() as conn:
        conn.execute("UPDATE principals SET status='disabled'")

    for email in ('Student@example.invalid', 'unknown@example.invalid'):
        with pytest.raises(Rejected) as denied:
            sessions.login(email, data['new_password'])
        assert (denied.value.status, denied.value.code) == (401, 'AUTH_REQUIRED')

    with transaction() as conn:
        for table in ('devices', 'auth_sessions', 'access_credentials', 'refresh_credentials'):
            assert conn.execute(f'SELECT count(*) AS n FROM {table}').fetchone()['n'] == 0


def test_t32_login_denial_distribution(service, monkeypatch):
    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'confirm', kdf)
    challenges, clock, _ = service
    with transaction() as conn:
        password_row = conn.execute(
            "SELECT secret_digest, xmin::text AS version FROM auth_credentials WHERE kind='password'",
        ).fetchone()

    verify = PasswordKDF.verify
    calls = []

    def observed_verify(self, digest, password):
        result = verify(self, digest, password)
        calls.append((digest == password_row['secret_digest'], result))
        return result

    monkeypatch.setattr(PasswordKDF, 'verify', observed_verify)
    origin = 'https://yanshi.invalid'
    cases = (
        ('wrong_password', 'Student@example.invalid', 'another synthetic password', (True, False)),
        ('unknown_identifier', 'unknown@example.invalid', data['new_password'], (False, False)),
        ('disabled_principal', 'Student@example.invalid', data['new_password'], (True, True)),
    )
    samples = {case[0]: [] for case in cases}
    with TestClient(create_app(challenges, registration, origin), base_url=origin) as client:
        for round_number in range(30):
            # Rotate the order and begin a fresh synthetic budget window each round.
            clock[0] += timedelta(minutes=15)
            start_index = round_number % len(cases)
            for label, identifier, password, expected_call in cases[start_index:] + cases[:start_index]:
                if label != 'unknown_identifier':
                    status = 'disabled' if label == 'disabled_principal' else 'active'
                    with transaction() as conn:
                        conn.execute("UPDATE principals SET status=%s", (status,))
                calls.clear()
                start = perf_counter()
                response = client.post('/api/v1/auth/login', headers={'Origin': origin}, json={
                    'identifier': identifier, 'password': password,
                })
                samples[label].append((perf_counter() - start) * 1000)
                assert calls == [expected_call]
                assert response.status_code == 401
                assert response.headers['content-type'] == 'application/problem+json'
                assert response.headers['cache-control'] == 'no-store'
                assert 'set-cookie' not in response.headers
                assert 'retry-after' not in response.headers
                body = response.json()
                assert UUID(body.pop('trace_id')).version == 4
                assert body == {
                    'type': 'urn:yanshi:problem:auth_required',
                    'title': 'AUTH_REQUIRED',
                    'status': 401,
                    'code': 'AUTH_REQUIRED',
                    'retryable': False,
                }

    with transaction() as conn:
        assert conn.execute("SELECT xmin::text AS version FROM auth_credentials").fetchall() == [
            {'version': password_row['version']},
        ]
        for table in ('devices', 'auth_sessions', 'access_credentials', 'refresh_credentials'):
            assert conn.execute(f'SELECT count(*) AS n FROM {table}').fetchone()['n'] == 0

    summary = {}
    for label, elapsed in samples.items():
        percentiles = quantiles(elapsed, n=100, method='inclusive')
        summary[label] = {
            'samples': len(elapsed),
            'p50_ms': round(median(elapsed), 2),
            'p95_ms': round(percentiles[94], 2),
            'p99_ms': round(percentiles[98], 2),
        }
    print('T32 synthetic HTTP denial latency: ' + dumps(summary, sort_keys=True))


def test_t34_credential_change_while_kdf_is_outside_lock(service, monkeypatch):
    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'confirm', kdf)
    app, clock, inbox = service
    sessions = Sessions(app.secrets,kdf,app.clock)
    verify = kdf.verify
    def changed(encoded, supplied):
        assert verify(encoded, supplied)
        with transaction() as conn:
            conn.execute("UPDATE auth_credentials SET status='revoked',revision=revision+1 WHERE kind='password'")
        return True
    monkeypatch.setattr(kdf, 'verify', changed)
    with pytest.raises(Rejected) as denied:
        sessions.login('Student@example.invalid',data['new_password'])
    assert denied.value.status == 401
    with transaction() as conn:
        assert conn.execute('SELECT count(*) AS n FROM auth_sessions').fetchone()['n'] == 0
