from collections import Counter
from contextlib import contextmanager
import logging
import socket
import ssl
import subprocess
from threading import Thread
from time import monotonic, sleep

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from test_challenges import service
from test_registration import policy
from backend.api import create_app
from backend.database import transaction
from backend.registration import Registration
from backend.security import SyntheticDelivery


@contextmanager
def diagnostic_client(challenges, registration, transport, tmp_path):
    if transport == 'asgi':
        origin = 'https://yanshi.invalid'
        with TestClient(create_app(challenges, registration, origin), base_url=origin) as client:
            yield client, origin
        return

    key, cert = tmp_path / 'key.pem', tmp_path / 'cert.pem'
    subprocess.run([
        'openssl', 'req', '-x509', '-nodes', '-newkey', 'rsa:2048',
        '-subj', '/CN=localhost', '-addext', 'subjectAltName=IP:127.0.0.1',
        '-days', '1', '-keyout', str(key), '-out', str(cert),
    ], check=True, capture_output=True)
    trust = ssl.create_default_context(cafile=str(cert))
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        origin = f'https://127.0.0.1:{listener.getsockname()[1]}'
        app = create_app(challenges, registration, origin)
        server = uvicorn.Server(uvicorn.Config(
            app, ssl_keyfile=str(key), ssl_certfile=str(cert), log_config=None, access_log=True,
        ))
        thread = Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 5
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.01)
            assert server.started, 'The synthetic TLS diagnostic server did not start'
            with httpx.Client(base_url=origin, verify=trust, trust_env=False) as client:
                yield client, origin
        finally:
            server.should_exit = True
            thread.join(timeout=5)


@pytest.mark.parametrize('transport', ['asgi', 'https'])
def test_t48_synthetic_identity_keeps_secrets_out_of_diagnostics_and_receipts(
    service, caplog, capfd, monkeypatch, tmp_path, transport,
):
    caplog.set_level(logging.DEBUG)
    # HTTP client wire debug can include cookie values and is outside the server diagnostics.
    caplog.set_level(logging.WARNING, logger='httpcore')
    if transport == 'https':
        for name in ('uvicorn.access', 'uvicorn.error'):
            logger = logging.getLogger(name)
            caplog.set_level(logging.DEBUG, logger=name)
            monkeypatch.setattr(logger, 'handlers', [caplog.handler])
            monkeypatch.setattr(logger, 'propagate', False)
    try:
        request_count = run_t48_diagnostics(service, caplog, capfd, tmp_path, transport)
    except Exception as error:
        pytest.fail(f'T48 {transport} matrix failed ({type(error).__name__})', pytrace=False)
    finally:
        # Preserve only sanitized assertions and summary output in failed test reports.
        caplog.clear()
        capfd.readouterr()
    if transport == 'https':
        print(f'T48 HTTPS: ten operations, {request_count} matching Uvicorn access records, diagnostic scan passed')


def run_t48_diagnostics(service, caplog, capfd, tmp_path, transport):
    challenges, _, inbox = service
    document = policy()
    registration = Registration(challenges)
    with pytest.raises(RuntimeError, match='Synthetic HTTPS origin'):
        create_app(challenges, registration, 'https://yanshi.invalid', environment='production')
    with pytest.raises(RuntimeError, match='outside synthetic environment'):
        SyntheticDelivery('production', lambda *_: None)

    challenge_payload = {
        'purpose': 'registration', 'channel': 'email', 'target': 'Student@example.invalid',
    }
    password = 'synthetic trace-check password'
    login_payload = {'identifier': challenge_payload['target'], 'password': password}
    refresh_cookie = '__Host-yanshi-refresh'
    csrf_cookie = '__Host-yanshi-csrf'

    expected_requests = Counter()
    with diagnostic_client(challenges, registration, transport, tmp_path) as (client, origin):
        def request(method, path, status=200, **kwargs):
            target = '/api/v1' + path
            response = client.request(method, target, **kwargs)
            assert response.status_code == status
            assert response.headers['cache-control'] == 'no-store'
            assert response.headers['referrer-policy'] == 'no-referrer'
            expected_requests[method, target, status] += 1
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
    if any(secret in value for secret in secrets for value in observable):
        pytest.fail('Identity secret in diagnostics', pytrace=False)
    if transport == 'https':
        access_requests = Counter(
            (record.args[1], record.args[2], record.args[4])
            for record in caplog.records if record.name == 'uvicorn.access'
        )
        if access_requests != expected_requests:
            pytest.fail('Uvicorn access records did not match the HTTPS requests', pytrace=False)
        if not any(record.name == 'uvicorn.error' for record in caplog.records):
            pytest.fail('Uvicorn server diagnostics were not captured', pytrace=False)
    return sum(expected_requests.values())
