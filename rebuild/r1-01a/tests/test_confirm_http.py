from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient

from backend.api import create_app
from backend.database import transaction
from backend.sessions import Sessions
from backend.security import PasswordKDF
from test_challenges import service
from test_registration import confirmation_fixture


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


def test_t22_t28_t30_confirmation_rejections_preserve_intent(service):
    registration, intent, payload, _ = confirmation_fixture(service)
    origin = 'https://yanshi.invalid'
    client = TestClient(create_app(service[0], registration, origin))
    path = '/api/v1/auth/registration-intents/' + intent['intent_id'] + '/confirm'
    headers = {'Origin': origin, 'Idempotency-Key': 'confirm-rejected'}
    for additional, status in [({'accepted_document_ids':['00000000-0000-4000-8000-000000000007']},409),
                               ({'accepted_document_ids':payload['accepted_document_ids']*2},422),
                               ({'new_password':'short'},422),({'invite_code':'unused'},503)]:
        r = client.post(path, json={**payload, **additional}, headers=headers)
        assert r.status_code == status and r.headers['content-type'].startswith('application/problem+json')
    with transaction() as conn:
        assert conn.execute('SELECT count(*) AS n FROM accounts').fetchone()['n'] == 0
        assert conn.execute('SELECT status FROM registration_intents').fetchone()['status'] == 'challenge_verified'
