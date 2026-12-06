from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from time import perf_counter

import pytest

from test_challenges import service
from test_registration import confirmation_fixture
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
