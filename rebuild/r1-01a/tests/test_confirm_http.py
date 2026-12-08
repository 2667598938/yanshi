from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from queue import Queue
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from test_challenges import issue, service
from test_registration import confirmation_fixture
from backend import registration as registration_module
from backend.api import create_app
from backend.database import transaction
from backend.sessions import Sessions


def test_t23_t24_simultaneous_confirm_and_replay(service):
    registration, intent, payload, kdf = confirmation_fixture(service)
    origin = 'https://yanshi.invalid'
    client = TestClient(create_app(service[0], registration, origin))
    path = '/api/v1/auth/registration-intents/' + intent['intent_id'] + '/confirm'
    headers = {'Origin': origin, 'Idempotency-Key': 'confirm-once'}
    barrier = Barrier(2)
    def confirm():
        barrier.wait(timeout=6)
        return client.post(path, json=payload, headers=headers)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(confirm) for _ in range(2)]
        responses = [f.result(timeout=15) for f in results]
    assert all(r.status_code == 200 for r in responses)
    assert responses[0].json() == responses[1].json()
    result = responses[0].json()
    assert set(result) == {'account_id', 'login_required'} and result['login_required'] is True
    assert not any('set-cookie' in r.headers for r in responses)
    with transaction() as conn:
        for table in ('principals','accounts','auth_identities','auth_credentials','legal_acceptances','command_receipts','domain_outbox'):
            assert conn.execute('SELECT count(*) AS n FROM ' + table).fetchone()['n'] == 1
        event = conn.execute('SELECT event_type,payload FROM domain_outbox').fetchone()
        assert event == {'event_type':'AccountCreated','payload':{'account_id':result['account_id'],'registration_policy_version':'1'}}
        assert conn.execute('SELECT count(*) AS n FROM auth_sessions').fetchone()['n'] == 0
    # Closing registration does not disable a previously created account.
    with transaction() as conn:
        conn.execute('UPDATE auth_registration_policy_guard SET registration_open=false')
    sessions = Sessions(service[0].secrets, kdf, service[0].clock)
    assert sessions.login('Student@example.invalid', payload['new_password'])[0]['session_id']


def test_t24_two_same_target_intents_only_active_lineage_can_confirm(service, monkeypatch, record_property):
    registration, earlier, payload, _ = confirmation_fixture(service)
    challenges, clock, inbox = service
    clock[0] += timedelta(seconds=60)
    challenge = issue(challenges, 'replacement')
    proof = challenges.verify(challenge['challenge_id'], inbox[challenge['challenge_id']])
    active = registration.intent(proof['verification_ticket'])
    assert active['intent_id'] != earlier['intent_id']

    entered = Barrier(2)
    pids = Queue()

    @contextmanager
    def simultaneous_confirmation():
        with transaction() as conn:
            pids.put(conn.info.backend_pid)
            entered.wait(timeout=8)
            yield conn

    monkeypatch.setattr(registration_module, 'transaction', simultaneous_confirmation)
    origin = 'https://yanshi.invalid'
    app = create_app(challenges, registration, origin)

    def confirm(intent, key):
        with TestClient(app, base_url=origin) as client:
            return client.post(
                f"/api/v1/auth/registration-intents/{intent['intent_id']}/confirm",
                json={**payload, 'intent_ticket': intent['intent_ticket']},
                headers={'Origin': origin, 'Idempotency-Key': key},
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        older = pool.submit(confirm, earlier, 'confirm-superseded')
        newer = pool.submit(confirm, active, 'confirm-active')
        old_response, active_response = older.result(timeout=12), newer.result(timeout=12)
    backend_pids = {pids.get(timeout=1), pids.get(timeout=1)}
    assert len(backend_pids) == 2
    record_property('postgres_backend_pids', ','.join(map(str, sorted(backend_pids))))
    assert old_response.status_code == 409 and old_response.json()['code'] == 'STATE_CONFLICT'
    assert active_response.status_code == 200 and active_response.json()['login_required'] is True
    with transaction() as conn:
        for table in ('principals', 'accounts', 'auth_identities', 'auth_credentials',
                      'legal_acceptances', 'command_receipts', 'domain_outbox'):
            assert conn.execute(f'SELECT count(*) AS n FROM {table}').fetchone()['n'] == 1
        events = conn.execute('SELECT event_type FROM domain_outbox').fetchall()
        assert events == [{'event_type': 'AccountCreated'}]


def test_t22_t28_t30_confirmation_rejections_preserve_intent(service):
    registration, intent, payload, _ = confirmation_fixture(service)
    origin = 'https://yanshi.invalid'
    client = TestClient(create_app(service[0], registration, origin))
    path = '/api/v1/auth/registration-intents/' + intent['intent_id'] + '/confirm'
    headers = {'Origin': origin, 'Idempotency-Key': 'confirm-rejected'}
    without_password = {key: value for key, value in payload.items() if key != 'new_password'}
    cases = [
        ({**payload, 'accepted_document_ids': ['00000000-0000-4000-8000-000000000007']}, 409),
        ({**payload, 'accepted_document_ids': payload['accepted_document_ids'] * 2}, 422),
        ({**payload, 'accepted_document_ids': []}, 422),
        ({**payload, 'new_password': 'short'}, 422),
        ({**payload, 'new_password': 'synthetic weak password'}, 422),
        (without_password, 422),
        ({**payload, 'invite_code': 'unused'}, 503),
    ]
    for body, status in cases:
        r = client.post(path, json=body, headers=headers)
        assert r.status_code == status and r.headers['content-type'].startswith('application/problem+json')
    with transaction() as conn:
        assert conn.execute('SELECT count(*) AS n FROM accounts').fetchone()['n'] == 0
        assert conn.execute('SELECT status FROM registration_intents').fetchone()['status'] == 'challenge_verified'
        assert conn.execute("SELECT consumed_at FROM purpose_tickets WHERE purpose='registration_confirm'").fetchone()['consumed_at'] is None


@pytest.mark.parametrize('ticket, status, code', [
    (None, 422, 'VALIDATION_FAILED'),
    ('A' * 43, 401, 'AUTH_REQUIRED'),
], ids=['missing-ticket', 'unknown-ticket'])
def test_t18_t28_confirmation_requires_intent_ticket(service, ticket, status, code):
    registration, intent, payload, _ = confirmation_fixture(service)
    origin = 'https://yanshi.invalid'
    path = f"/api/v1/auth/registration-intents/{intent['intent_id']}/confirm"
    request = {key: value for key, value in payload.items() if key != 'intent_ticket'}
    if ticket is not None:
        request['intent_ticket'] = ticket
    headers = {'Origin': origin, 'Idempotency-Key': 'confirm-without-valid-proof'}
    with TestClient(create_app(service[0], registration, origin), base_url=origin) as client:
        response = client.post(path, json=request, headers=headers)
        assert response.status_code == status
        assert response.json()['code'] == code
        assert response.headers['content-type'] == 'application/problem+json'
        assert 'set-cookie' not in response.headers

    with transaction() as conn:
        intents = conn.execute('SELECT id::text AS id, status FROM registration_intents').fetchall()
        assert intents == [{'id': intent['intent_id'], 'status': 'challenge_verified'}]
        proofs = conn.execute(
            "SELECT intent_id::text AS intent_id, consumed_at FROM purpose_tickets WHERE purpose='registration_confirm'",
        ).fetchall()
        assert proofs == [{'intent_id': intent['intent_id'], 'consumed_at': None}]
        for table in ('principals', 'accounts', 'auth_identities', 'auth_credentials', 'legal_acceptances',
                      'devices', 'auth_sessions', 'refresh_credentials', 'access_credentials',
                      'command_receipts', 'domain_outbox'):
            assert conn.execute(f'SELECT count(*) AS n FROM {table}').fetchone()['n'] == 0
