from datetime import timedelta
from time import perf_counter

import pytest

from backend.challenges import Rejected
from backend.database import transaction
from backend.sessions import Sessions
from test_challenges import service
from test_registration import confirmation_fixture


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
