import logging

import pytest
from fastapi.testclient import TestClient

from test_challenges import service
from test_registration import policy
from backend.api import create_app
from backend.database import transaction
from backend.registration import Registration
from backend.security import SyntheticDelivery


def test_t48_synthetic_identity_keeps_secrets_out_of_diagnostics_and_receipts(service, caplog, capfd):
    challenges, _, inbox = service
    document = policy()
    registration = Registration(challenges)
    origin = 'https://yanshi.invalid'
    caplog.set_level(logging.DEBUG)
    with pytest.raises(RuntimeError, match='Synthetic HTTPS origin'):
        create_app(challenges, registration, origin, environment='production')
    with pytest.raises(RuntimeError, match='outside synthetic environment'):
        SyntheticDelivery('production', lambda *_: None)
    app = create_app(challenges, registration, origin)

    challenge_payload = {
        'purpose': 'registration', 'channel': 'email', 'target': 'Student@example.invalid',
    }
    password = 'synthetic trace-check password'
    login_payload = {'identifier': challenge_payload['target'], 'password': password}
    refresh_cookie = '__Host-yanshi-refresh'
    csrf_cookie = '__Host-yanshi-csrf'

    with TestClient(app, base_url=origin) as client:
        def request(method, path, status=200, **kwargs):
            response = client.request(method, '/api/v1' + path, **kwargs)
            assert response.status_code == status
            assert response.headers['cache-control'] == 'no-store'
            assert response.headers['referrer-policy'] == 'no-referrer'
            return response

        write = {'Origin': origin, 'Idempotency-Key': 'trace-check'}
        request('GET', '/auth/providers')
        request('GET', '/auth/legal-documents?limit=0', 422)
        assert request('GET', '/auth/legal-documents').json()['items'][0]['id'] == str(document)
        request('POST', '/auth/challenges', 401, json=challenge_payload)
        challenge = request('POST', '/auth/challenges', headers=write, json=challenge_payload).json()['challenge_id']
        code = inbox[challenge]
        verify_path = f'/auth/challenges/{challenge}/verify'
        wrong_code = '445511' if code != '445511' else '445512'
        request('POST', verify_path, 401, headers=write, json={'proof': wrong_code})
        verified = request('POST', verify_path, headers=write, json={'proof': code}).json()['verification_ticket']
        request('POST', '/auth/registration-intents', 422, headers=write, json={})
        intent = request('POST', '/auth/registration-intents', headers=write,
                         json={'verification_ticket': verified}).json()
        confirm_path = f"/auth/registration-intents/{intent['intent_id']}/confirm"
        confirm = {
            'intent_ticket': intent['intent_ticket'], 'accepted_document_ids': [str(document)],
            'new_password': password,
        }
        request('POST', confirm_path, 422, headers=write, json={**confirm, 'new_password': 'short'})
        # Discard the first successful response at the client boundary and retry the same command.
        request('POST', confirm_path, headers=write, json=confirm)
        retried = request('POST', confirm_path, headers=write, json=confirm).json()
        assert set(retried) == {'account_id', 'login_required'} and retried['login_required'] is True
        request('POST', '/auth/login', 401, headers=write,
                json={**login_payload, 'password': 'synthetic incorrect password'})
        logged = request('POST', '/auth/login', headers=write, json=login_payload).json()
        first_refresh, first_csrf = client.cookies.get(refresh_cookie), client.cookies.get(csrf_cookie)
        assert first_refresh and first_csrf
        request('POST', '/auth/refresh', 401, headers=write, json={})
        rotated = request('POST', '/auth/refresh', headers={**write, 'X-CSRF-Token': first_csrf}, json={}).json()
        second_refresh, second_csrf = client.cookies.get(refresh_cookie), client.cookies.get(csrf_cookie)
        assert second_refresh and second_csrf
        request('GET', '/me/sessions', 401)
        auth = {'Authorization': 'Bearer ' + rotated['access_token']}
        listing = request('GET', '/me/sessions', headers=auth).json()['items']
        revoke_path = f"/me/sessions/{rotated['session_id']}/revoke"
        revision = {'expected_revision': listing[0]['revision']}
        request('POST', revoke_path, 401, headers=write, json=revision)
        request('POST', revoke_path, headers={**write, **auth}, json=revision)

    with transaction() as conn:
        receipts = conn.execute('SELECT command_key, receipt_payload FROM command_receipts').fetchall()
        events = conn.execute('SELECT event_type, payload FROM domain_outbox').fetchall()
        deliveries = conn.execute('SELECT status, external_id, cost_minor FROM verification_deliveries').fetchall()
    assert {row['command_key'] for row in receipts} == {'identity.registration.confirm', 'identity.session.revoke'}
    assert len(receipts) == 2
    assert {row['event_type'] for row in events} == {'AccountCreated', 'SessionRevoked'}
    assert len(events) == 2
    assert len(deliveries) == 1 and deliveries[0]['cost_minor'] in (None, 0)
    captured = capfd.readouterr()
    observable = (caplog.text, captured.out, captured.err, repr(receipts), repr(events), repr(deliveries))
    secrets = {
        code, password, 'synthetic incorrect password', verified, intent['intent_ticket'],
        logged['access_token'], rotated['access_token'], first_refresh, second_refresh, first_csrf, second_csrf,
    }
    assert all(secret not in value for secret in secrets for value in observable), 'Identity secret in diagnostics'
