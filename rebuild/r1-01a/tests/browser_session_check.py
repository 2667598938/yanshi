"""Explicit Chromium integration check, using the dedicated synthetic PostgreSQL fixture."""

from contextlib import contextmanager
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
import httpx
from playwright.sync_api import expect, sync_playwright
from psycopg.types.json import Jsonb
import pytest
import uvicorn

from test_challenges import service
from test_registration import confirmation_fixture, policy
from backend.api import create_app
from backend.database import transaction
from backend.registration import Registration


CLIENT_MODULE = Path(__file__).resolve().parents[3] / 'web/src/api/identity.js'
PAGE = """<script type="module">
import { createIdentityClient } from '/identity.js';
window.identity = createIdentityClient();
</script>"""


@contextmanager
def identity_upstream(challenges, registration, tmp_path, *, registration_dist=None, session_dist=None,
                      public_origin=None):
    key, cert = tmp_path / 'key.pem', tmp_path / 'cert.pem'
    subprocess.run([
        'openssl', 'req', '-x509', '-nodes', '-newkey', 'rsa:2048',
        '-subj', '/CN=localhost', '-addext', 'subjectAltName=IP:127.0.0.1',
        '-days', '1', '-keyout', str(key), '-out', str(cert),
    ], check=True, capture_output=True)

    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        origin = f'https://127.0.0.1:{listener.getsockname()[1]}'
        app = create_app(challenges, registration, public_origin or origin)
        app.get('/')(lambda: HTMLResponse(PAGE))
        app.get('/identity.js')(lambda: FileResponse(CLIENT_MODULE, media_type='text/javascript'))
        if session_dist is not None:
            app.mount('/identity-a5/session', StaticFiles(directory=session_dist, html=True))
        if registration_dist is not None:
            app.mount('/identity-a5/registration', StaticFiles(directory=registration_dist, html=True))

            @app.get('/legal/{name}')
            def synthetic_legal_document(name):
                documents = {
                    'synthetic-terms-v1': '合成用户协议第一版',
                    'synthetic-terms-v2': '合成用户协议第二版',
                    'synthetic-privacy-v1': '合成隐私政策第一版',
                }
                if name not in documents:
                    return PlainTextResponse('未找到协议', status_code=404)
                return PlainTextResponse(documents[name])
        server = uvicorn.Server(uvicorn.Config(
            app, ssl_keyfile=str(key), ssl_certfile=str(cert), access_log=False, log_level='warning',
        ))
        thread = Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)

        def stop():
            server.should_exit = True
            thread.join(timeout=5)

        thread.start()
        try:
            deadline = monotonic() + 5
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.01)
            assert server.started, 'The synthetic TLS test server did not start'
            yield origin, stop
        finally:
            stop()


@contextmanager
def identity_browser(challenges, registration, tmp_path, *, registration_dist=None, session_dist=None):
    with identity_upstream(
        challenges, registration, tmp_path, registration_dist=registration_dist, session_dist=session_dist,
    ) as (origin, _):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path='/usr/bin/chromium')
            try:
                yield browser, origin
            finally:
                browser.close()


def test_native_browser_session_coordination(service, tmp_path):
    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'browser-confirm', kdf)
    published_id, = data['accepted_document_ids']
    with transaction() as connection:
        published_at = connection.execute(
            'SELECT published_at FROM legal_documents WHERE id = %s', (published_id,),
        ).fetchone()['published_at']
        connection.execute("""
            INSERT INTO legal_documents (document_key, version, content_ref, content_hash, status)
            VALUES ('draft', 1, '/legal/synthetic-draft', decode('02', 'hex'), 'draft')
        """)
    with identity_browser(service[0], registration, tmp_path) as (browser, origin):
        context = browser.new_context(ignore_https_errors=True)
        first, second = context.new_page(), context.new_page()
        for tab in (first, second):
            tab.goto(origin)
            tab.wait_for_function('window.identity && isSecureContext && navigator.locks')

        assert context.cookies(origin) == []
        with first.expect_response(f'{origin}/api/v1/auth/legal-documents') as legal_response:
            legal = first.evaluate('() => identity.legalDocuments()')
        response = legal_response.value
        assert response.status == 200
        assert response.request.method == 'GET'
        assert 'authorization' not in response.request.headers
        assert legal == {
            'items': [{
                'id': published_id,
                'document_key': 'terms',
                'version': '1',
                'content_ref': '/legal/synthetic-terms-v1',
                'published_at': published_at.isoformat(),
            }],
            'next_cursor': None,
        }
        print('HTTPS pre-login legal list: only published version and reference, no next cursor')

        password = data['new_password']
        login = "password => identity.login('Student@example.invalid', password)"
        old = first.evaluate(login, password)
        second.evaluate('() => identity.refresh()')

        # Hold the native lock until both tabs are queued, then let them rotate.
        first.evaluate("""() => {
            window.lockHeld = new Promise(ready => {
                navigator.locks.request('yanshi-r1-identity-session', () => {
                    return new Promise(release => { window.releaseLock = release; ready(); });
                });
            });
        }""")
        first.evaluate('window.lockHeld')
        for tab in (first, second):
            tab.evaluate('() => { window.rotation = identity.refresh() }')
        first.wait_for_function("""async () => (await navigator.locks.query()).pending
            .filter(lock => lock.name === 'yanshi-r1-identity-session').length === 2""")
        first.evaluate('window.releaseLock()')
        assert [tab.evaluate('window.rotation') for tab in (first, second)] == [old, old]
        assert first.evaluate("!document.cookie.includes('__Host-yanshi-refresh=')")
        assert {c['name']: c['httpOnly'] for c in context.cookies()} == {
            '__Host-yanshi-refresh': True, '__Host-yanshi-csrf': False,
        }

        new = second.evaluate(login, password)
        assert new['id'] != old['id']
        first.evaluate("""async ({id}) => {
            const {items} = await identity.listSessions();
            const target = items.find(item => item.id === id);
            await identity.revokeSession(id, target.revision, 'browser-logout');
        }""", old)
        assert second.evaluate('() => identity.refresh()') == new
        print(f'Chromium {browser.version}: HTTPS native locks, two-tab refresh, and old-tab revoke passed')

        # Use a separate browser context for the device that should survive logout.
        other_context = browser.new_context(ignore_https_errors=True)
        other_device = other_context.new_page()
        other_device.goto(origin)
        other_device.wait_for_function('window.identity && isSecureContext && navigator.locks')
        survivor = other_device.evaluate(login, password)
        assert survivor['id'] != new['id']
        assert {cookie['name'] for cookie in context.cookies(origin)} == {
            '__Host-yanshi-refresh', '__Host-yanshi-csrf',
        }

        revoked = second.evaluate("""async (id) => {
            const {items} = await identity.listSessions();
            const current = items.find(item => item.id === id);
            const result = await identity.revokeSession(id, current.revision, 'current-browser-logout');
            return result.data.revoked;
        }""", new['id'])
        assert revoked is True
        assert context.cookies(origin) == []

        requests_after_logout = []
        second.on('request', lambda request: requests_after_logout.append(request.url))
        assert second.evaluate("""async () => {
            try { await identity.listSessions(); return null; }
            catch (error) { return {code: error.code, status: error.status}; }
        }""") == {'code': 'AUTH_REQUIRED', 'status': 401}
        assert requests_after_logout == []

        assert other_device.evaluate('() => identity.refresh()') == survivor
        states = other_device.evaluate("""async () => Object.fromEntries(
            (await identity.listSessions()).items.map(({id, status}) => [id, status])
        )""")
        assert states[new['id']] == 'revoked'
        assert states[survivor['id']] == 'active'
        other_context.close()
        print('HTTPS current-session logout: cookies cleared, local access denied, other device still active')

        page = context.new_page()
        insecure = 'http://identity-test.invalid'
        requests = []
        page.on('request', lambda request: requests.append(request.url))
        page.route(insecure + '/', lambda route: route.fulfill(content_type='text/html', body=PAGE))
        page.route(insecure + '/identity.js', lambda route: route.fulfill(
            content_type='text/javascript', path=CLIENT_MODULE,
        ))
        page.goto(insecure)
        page.wait_for_function('window.identity')
        assert page.evaluate('!isSecureContext && navigator.locks === undefined')
        errors = page.evaluate("""async () => {
            const operations = [
                () => identity.login('student@example.invalid', 'synthetic placeholder'),
                () => identity.refresh(),
                () => identity.revokeSession('unused', '0', 'unused'),
            ];
            const codes = [];
            for (const run of operations) {
                try { await run(); codes.push(null); }
                catch (error) { codes.push(error.code); }
            }
            return codes;
        }""")
        assert errors == ['SESSION_LOCK_UNAVAILABLE'] * 3
        assert requests == [insecure + '/', insecure + '/identity.js']
        print('Native insecure context: no Web Locks; login, refresh and revoke rejected, zero API requests')


def seed_paginated_legal_documents():
    with transaction() as connection:
        documents = connection.execute("""
            INSERT INTO legal_documents (document_key, version, content_ref, content_hash, published_at, status)
            SELECT 'terms-' || n, n, '/legal/synthetic-terms-' || n, decode('01', 'hex'), now(), 'published'
            FROM generate_series(1, 51) AS n
            RETURNING id, document_key, version, content_ref, published_at
        """).fetchall()
        connection.execute("""
            INSERT INTO legal_documents (document_key, version, content_ref, content_hash, status)
            VALUES ('draft', 1, '/legal/synthetic-draft', decode('02', 'hex'), 'draft')
        """)
        connection.execute(
            'UPDATE auth_registration_policy_guard SET active_legal_ids = %s',
            (Jsonb([str(doc['id']) for doc in documents]),),
        )
    return documents


def test_prelogin_legal_pagination(service, tmp_path):
    documents = seed_paginated_legal_documents()
    expected = {
        str(doc['id']): {
            'id': str(doc['id']),
            'document_key': doc['document_key'],
            'version': str(doc['version']),
            'content_ref': doc['content_ref'],
            'published_at': doc['published_at'].isoformat(),
        }
        for doc in documents
    }

    challenges = service[0]
    with identity_browser(challenges, Registration(challenges), tmp_path) as (browser, origin):
        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        page.goto(origin)
        page.wait_for_function('window.identity && isSecureContext')
        endpoint = f'{origin}/api/v1/auth/legal-documents'
        with page.expect_response(endpoint) as first_response:
            first = page.evaluate('() => identity.legalDocuments()')
        cursor = first['next_cursor']
        assert len(first['items']) == 50
        assert isinstance(cursor, str) and cursor
        with page.expect_response(lambda response: response.url.startswith(endpoint + '?')) as last_response:
            last = page.evaluate('cursor => identity.legalDocuments(cursor)', cursor)
        assert parse_qs(urlsplit(last_response.value.url).query) == {'cursor': [cursor]}

        assert len(last['items']) == 1
        assert last['next_cursor'] is None
        assert {doc['id']: doc for doc in first['items'] + last['items']} == expected
        for response in (first_response.value, last_response.value):
            assert response.status == 200
            assert response.request.method == 'GET'
            assert 'authorization' not in response.request.headers
        assert context.cookies(origin) == []
        print(f'Chromium {browser.version}: pre-login legal pagination returned 50 + 1 published items')


def prepare_browser_registration(page, email, inbox):
    challenge = page.evaluate("email => identity.issueChallenge(email, 'browser-registration-issue')", email)
    assert challenge['state'] == 'delivered'
    challenge_id = challenge['challenge_id']
    verified = page.evaluate(
        '({id, proof}) => identity.verifyChallenge(id, proof)',
        {'id': challenge_id, 'proof': inbox[challenge_id]},
    )
    intent = page.evaluate(
        'ticket => identity.createRegistrationIntent(ticket)', verified['verification_ticket'],
    )
    assert intent['state'] == 'challenge_verified'
    legal = page.evaluate('() => identity.legalDocuments()')
    return intent, [document['id'] for document in legal['items']]


def test_browser_registration_requires_explicit_login(service, tmp_path):
    challenges, _, inbox = service
    document_id = str(policy())
    email = 'browser-registration@example.invalid'
    password = 'a strong synthetic password'
    with identity_browser(challenges, Registration(challenges), tmp_path) as (browser, origin):
        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        page.goto(origin)
        page.wait_for_function('window.identity && isSecureContext && navigator.locks')

        intent, document_ids = prepare_browser_registration(page, email, inbox)
        assert document_ids == [document_id]

        confirmed = page.evaluate(
            '({id, options}) => identity.confirmRegistration(id, options)',
            {
                'id': intent['intent_id'],
                'options': {
                    'intentTicket': intent['intent_ticket'],
                    'documentIds': document_ids,
                    'password': password,
                    'idempotencyKey': 'browser-registration-confirm',
                },
            },
        )
        assert set(confirmed) == {'account_id', 'login_required'}
        assert confirmed['login_required'] is True
        assert context.cookies(origin) == []
        with transaction() as connection:
            accounts = connection.execute('SELECT id, principal_id FROM accounts').fetchall()
            acceptances = connection.execute("""
                SELECT principal_id, document_id, intent_id, method FROM legal_acceptances
            """).fetchall()
            sessions = connection.execute('SELECT count(*) AS count FROM auth_sessions').fetchone()['count']
        assert len(accounts) == 1
        assert str(accounts[0]['id']) == confirmed['account_id']
        assert len(acceptances) == 1
        assert acceptances[0]['principal_id'] == accounts[0]['principal_id']
        assert str(acceptances[0]['document_id']) == document_id
        assert str(acceptances[0]['intent_id']) == intent['intent_id']
        assert acceptances[0]['method'] == 'explicit'
        assert sessions == 0

        logged_in = page.evaluate(
            '({email, password}) => identity.login(email, password)', {'email': email, 'password': password},
        )
        with transaction() as connection:
            sessions = connection.execute('SELECT id, principal_id FROM auth_sessions').fetchall()
        assert len(sessions) == 1
        assert str(sessions[0]['id']) == logged_in['id']
        assert sessions[0]['principal_id'] == accounts[0]['principal_id']
        print(f'Chromium {browser.version}: registration created one account and acceptance; only login created a session')


def test_browser_registration_retries_after_lost_confirmation(service, tmp_path):
    challenges, _, inbox = service
    document_id = str(policy())

    def committed_registration():
        with transaction() as connection:
            return {
                'accounts': connection.execute('SELECT id, principal_id FROM accounts').fetchall(),
                'acceptances': connection.execute("""
                    SELECT id, principal_id, document_id, intent_id FROM legal_acceptances
                """).fetchall(),
                'receipts': connection.execute("""
                    SELECT id, aggregate_ref, receipt_payload FROM command_receipts
                    WHERE command_key = 'identity.registration.confirm'
                """).fetchall(),
                'events': connection.execute("""
                    SELECT event_id, aggregate_id, receipt_id FROM domain_outbox
                    WHERE event_type = 'AccountCreated'
                """).fetchall(),
            }

    with identity_browser(challenges, Registration(challenges), tmp_path) as (browser, origin):
        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        page.goto(origin)
        page.wait_for_function('window.identity && isSecureContext && navigator.locks')
        intent, document_ids = prepare_browser_registration(page, 'browser-recovery@example.invalid', inbox)
        assert document_ids == [document_id]
        confirmation = {
            'id': intent['intent_id'],
            'options': {
                'intentTicket': intent['intent_ticket'],
                'documentIds': document_ids,
                'password': 'a strong synthetic password',
                'idempotencyKey': 'browser-registration-recovery',
            },
        }
        endpoint = f"{origin}/api/v1/auth/registration-intents/{intent['intent_id']}/confirm"
        upstream_results = []

        def discard_committed_response(route):
            # The upstream TLS request commits before Chromium's response is interrupted.
            response = route.fetch()
            try:
                upstream_results.append((response.status, response.json()))
            finally:
                response.dispose()
                route.abort()

        page.route(endpoint, discard_committed_response, times=1)
        assert page.evaluate("""async ({id, options}) => {
            try { await identity.confirmRegistration(id, options); return false; }
            catch (error) { return error instanceof TypeError; }
        }""", confirmation)
        assert len(upstream_results) == 1
        status, safe_result = upstream_results[0]
        assert status == 200
        assert set(safe_result) == {'account_id', 'login_required'}
        assert safe_result['login_required'] is True
        before_retry = committed_registration()
        account, = before_retry['accounts']
        acceptance, = before_retry['acceptances']
        receipt, = before_retry['receipts']
        event, = before_retry['events']
        assert str(account['id']) == safe_result['account_id']
        assert acceptance['principal_id'] == account['principal_id']
        assert str(acceptance['document_id']) == document_id
        assert str(acceptance['intent_id']) == intent['intent_id']
        assert receipt['aggregate_ref'] == event['aggregate_id'] == account['id']
        assert receipt['receipt_payload'] == safe_result
        assert event['receipt_id'] == receipt['id']

        assert page.evaluate(
            '({id, options}) => identity.confirmRegistration(id, options)', confirmation,
        ) == safe_result
        assert committed_registration() == before_retry
        assert context.cookies(origin) == []
        print(f'Chromium {browser.version}: lost registration response recovered the original receipt once')


def test_t41_browser_session_list_isolates_accounts(service, tmp_path):
    challenges, _, inbox = service
    document_id = str(policy())
    account_a = 'browser-session-a@example.invalid'
    account_b = 'browser-session-b@example.invalid'
    password = 'a strong synthetic password'

    with identity_browser(challenges, Registration(challenges), tmp_path) as (browser, origin):
        contexts = [browser.new_context(ignore_https_errors=True) for _ in range(3)]
        pages = [context.new_page() for context in contexts]
        for context, page in zip(contexts, pages):
            page.goto(origin)
            page.wait_for_function('window.identity && isSecureContext && navigator.locks')
            assert context.cookies(origin) == []

        registered_accounts = set()
        for page, email in ((pages[0], account_a), (pages[2], account_b)):
            intent, document_ids = prepare_browser_registration(page, email, inbox)
            assert document_ids == [document_id]
            registered = page.evaluate(
                '({id, options}) => identity.confirmRegistration(id, options)',
                {
                    'id': intent['intent_id'],
                    'options': {
                        'intentTicket': intent['intent_ticket'],
                        'documentIds': document_ids,
                        'password': password,
                        'idempotencyKey': 't41-browser-confirm',
                    },
                },
            )
            assert registered['login_required'] is True
            registered_accounts.add(registered['account_id'])
        assert len(registered_accounts) == 2

        session_ids = []
        for page, email in zip(pages, (account_a, account_a, account_b)):
            logged_in = page.evaluate(
                '({email, password}) => identity.login(email, password)', {'email': email, 'password': password},
            )
            session_ids.append(logged_in['id'])
        assert len(set(session_ids)) == 3

        a_first, a_second, b_first = session_ids
        own_sessions = ({a_first, a_second}, {a_first, a_second}, {b_first})
        public_fields = {'id', 'authenticated_at', 'expires_at', 'status', 'revision'}
        for page, expected_ids in zip(pages, own_sessions):
            with page.expect_response(f'{origin}/api/v1/me/sessions') as captured:
                result = page.evaluate('() => identity.listSessions()')
            assert captured.value.status == 200
            assert set(result) == {'items'}
            items = result['items']
            assert len(items) == len(expected_ids)
            assert {item['id'] for item in items} == expected_ids
            assert all(set(item) == public_fields for item in items)
            assert all(item['revision'] == '0' and item['status'] == 'active' for item in items)
        print(f'Chromium {browser.version}: T41 account A sees 2 sessions in both contexts; B sees 1')


def test_t22_browser_reloads_legal_documents_after_version_switch(service, tmp_path):
    challenges, _, inbox = service
    first_document = str(policy())

    with identity_browser(challenges, Registration(challenges), tmp_path) as (browser, origin):
        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        page.goto(origin)
        page.wait_for_function('window.identity && isSecureContext && navigator.locks')
        intent, accepted_ids = prepare_browser_registration(page, 'browser-policy-switch@example.invalid', inbox)
        original = page.evaluate('() => identity.legalDocuments()')
        assert accepted_ids == [first_document]
        assert [(item['id'], item['version'], item['content_ref']) for item in original['items']] == [
            (first_document, '1', '/legal/synthetic-terms-v1'),
        ]

        with transaction() as conn:
            before = conn.execute("""
                SELECT current_policy_version, active_legal_set_version, active_legal_ids
                FROM auth_registration_policy_guard FOR UPDATE
            """).fetchone()
            replacement = str(conn.execute("""
                INSERT INTO legal_documents (document_key, version, content_ref, content_hash, published_at, status)
                VALUES ('terms', 2, '/legal/synthetic-terms-v2', decode('02', 'hex'), now(), 'published')
                RETURNING id
            """).fetchone()['id'])
            # Change the published legal selection without invalidating the verification proof.
            after = conn.execute("""
                UPDATE auth_registration_policy_guard
                SET active_legal_ids = %s, active_legal_set_version = active_legal_set_version + 1
                RETURNING current_policy_version, active_legal_set_version, active_legal_ids
            """, (Jsonb([replacement]),)).fetchone()
        assert before == {
            'current_policy_version': 1, 'active_legal_set_version': 1, 'active_legal_ids': [first_document],
        }
        assert after == {
            'current_policy_version': 1, 'active_legal_set_version': 2, 'active_legal_ids': [replacement],
        }

        confirm_url = f"{origin}/api/v1/auth/registration-intents/{intent['intent_id']}/confirm"
        with page.expect_response(confirm_url) as captured:
            denied = page.evaluate("""async ({id, options}) => {
                try { await identity.confirmRegistration(id, options); return null; }
                catch (error) { return {code: error.code, status: error.status}; }
            }""", {
                'id': intent['intent_id'],
                'options': {
                    'intentTicket': intent['intent_ticket'],
                    'documentIds': accepted_ids,
                    'password': 'a strong synthetic password',
                    'idempotencyKey': 'browser-legal-version-switch',
                },
            })
        assert captured.value.status == 409
        assert denied == {'code': 'STATE_CONFLICT', 'status': 409}
        assert context.cookies(origin) == []
        with transaction() as conn:
            for table in ('accounts', 'legal_acceptances', 'auth_sessions', 'command_receipts', 'domain_outbox'):
                assert conn.execute(f'SELECT count(*) AS n FROM {table}').fetchone()['n'] == 0
            snapshot = conn.execute("""
                SELECT status, account_id FROM registration_intents WHERE id = %s
            """, (intent['intent_id'],)).fetchone()
            assert snapshot == {'status': 'challenge_verified', 'account_id': None}

        current = page.evaluate('() => identity.legalDocuments()')
        assert [(item['id'], item['version'], item['content_ref']) for item in current['items']] == [
            (replacement, '2', '/legal/synthetic-terms-v2'),
        ]
        assert current['next_cursor'] is None
        print(f'Chromium {browser.version}: T22 active legal set 1 -> 2, old confirmation 409, client read v2')


def build_identity_page(tmp_path_factory, entry):
    web = CLIENT_MODULE.parents[2]
    output = tmp_path_factory.mktemp(entry)
    build = subprocess.run([
        str(web / 'node_modules/.bin/vite'), 'build',
        '--config', f'{entry}/vite.config.js', '--outDir', str(output),
    ], cwd=web, capture_output=True, text=True)
    assert build.returncode == 0, build.stderr
    assert (output / 'index.html').is_file()
    assert not (output / 'sw.js').exists()
    return output


@pytest.fixture(scope='module')
def registration_dist(tmp_path_factory):
    return build_identity_page(tmp_path_factory, 'identity-a5')


@pytest.fixture(scope='module')
def session_dist(tmp_path_factory):
    return build_identity_page(tmp_path_factory, 'identity-session-a5')


def open_registration_page(browser, origin):
    context = browser.new_context(ignore_https_errors=True)
    page = context.new_page()
    with page.expect_response(f'{origin}/api/v1/auth/legal-documents') as captured:
        page.goto(f'{origin}/identity-a5/registration/')
    legal_response = captured.value
    assert legal_response.status == 200
    assert legal_response.headers['cache-control'] == 'no-store'
    assert 'authorization' not in legal_response.request.headers
    return context, page


def verify_email_on_page(page, origin, inbox, email):
    page.get_by_label('邮箱', exact=True).fill(email)
    with page.expect_response(f'{origin}/api/v1/auth/challenges') as issued:
        page.get_by_role('button', name='获取验证码').click()
    challenge = issued.value.json()
    assert issued.value.request.all_headers()['origin'] == origin
    code = inbox[challenge['challenge_id']]
    page.get_by_label('邮箱验证码').fill(code)
    with page.expect_response(f'{origin}/api/v1/auth/registration-intents') as intent:
        page.get_by_role('button', name='验证邮箱').click()
    assert intent.value.status == 200
    assert intent.value.request.all_headers()['origin'] == origin
    return intent.value.json()['intent_id']


def test_registration_page_reads_published_versions_and_requires_fresh_consent(
    service, tmp_path, registration_dist,
):
    challenges, _, inbox = service
    terms = str(policy())
    with transaction() as conn:
        privacy = str(conn.execute("""
            INSERT INTO legal_documents (document_key, version, content_ref, content_hash, published_at, status)
            VALUES ('privacy', 1, '/legal/synthetic-privacy-v1', decode('03', 'hex'), now(), 'published')
            RETURNING id
        """).fetchone()['id'])
        conn.execute("""
            INSERT INTO legal_documents (document_key, version, content_ref, content_hash, status)
            VALUES ('draft', 1, '/legal/synthetic-draft', decode('04', 'hex'), 'draft')
        """)
        conn.execute(
            'UPDATE auth_registration_policy_guard SET active_legal_ids = %s',
            (Jsonb([terms, privacy]),),
        )

    with identity_browser(
        challenges, Registration(challenges), tmp_path, registration_dist=registration_dist,
    ) as (browser, origin):
        context, page = open_registration_page(browser, origin)
        errors = []
        page.on('pageerror', lambda _: errors.append('page error'))
        terms_link = page.get_by_role('link', name='用户协议')
        expect(terms_link).to_have_attribute('href', '/legal/synthetic-terms-v1')
        expect(page.get_by_role('link', name='隐私政策')).to_be_visible()
        expect(page.get_by_role('link', name='draft')).to_have_count(0)
        with page.expect_popup() as opened:
            terms_link.click()
        document = opened.value
        expect(document.get_by_text('合成用户协议第一版')).to_be_visible()
        assert document.url == f'{origin}/legal/synthetic-terms-v1'
        document.close()
        assert context.cookies(origin) == []

        intent_id = verify_email_on_page(page, origin, inbox, 'registration-page@example.invalid')
        submit = page.get_by_role('button', name='创建账号')
        expect(submit).to_be_disabled()
        page.get_by_role('checkbox', name='我同意用户协议').check()
        page.get_by_role('checkbox', name='我同意隐私政策').check()

        confirm_url = f'{origin}/api/v1/auth/registration-intents/{intent_id}/confirm'
        page.get_by_label('设置密码').fill('synthetic weak password')
        with page.expect_response(confirm_url) as weak:
            submit.click()
        assert weak.value.status == 422
        expect(page.get_by_role('alert')).to_have_text('无法使用此密码，请输入另一组密码。')

        with transaction() as conn:
            current_terms = str(conn.execute("""
                INSERT INTO legal_documents (document_key, version, content_ref, content_hash, published_at, status)
                VALUES ('terms', 2, '/legal/synthetic-terms-v2', decode('02', 'hex'), now(), 'published')
                RETURNING id
            """).fetchone()['id'])
            conn.execute("""
                UPDATE auth_registration_policy_guard
                SET active_legal_ids = %s, active_legal_set_version = 2
            """, (Jsonb([current_terms, privacy]),))

        page.get_by_label('设置密码').fill('a strong synthetic password')
        with page.expect_response(confirm_url) as stale:
            submit.click()
        assert stale.value.status == 409
        assert stale.value.json()['code'] == 'STATE_CONFLICT'
        assert sorted(stale.value.request.post_data_json['accepted_document_ids']) == sorted([terms, privacy])
        expect(terms_link).to_have_attribute('href', '/legal/synthetic-terms-v2')
        expect(page.get_by_role('status')).to_have_text('协议已更新，请重新阅读并同意当前版本。')
        expect(page.get_by_role('checkbox', name='我同意用户协议')).not_to_be_checked()
        expect(page.get_by_role('checkbox', name='我同意隐私政策')).not_to_be_checked()
        expect(submit).to_be_disabled()
        with transaction() as conn:
            for table in ('accounts', 'legal_acceptances', 'auth_sessions', 'command_receipts', 'domain_outbox'):
                assert conn.execute(f'SELECT count(*) AS n FROM {table}').fetchone()['n'] == 0

        page.get_by_role('checkbox', name='我同意用户协议').check()
        page.get_by_role('checkbox', name='我同意隐私政策').check()
        page.get_by_label('设置密码').fill('a strong synthetic password')
        with page.expect_response(confirm_url) as confirmed:
            submit.click()
        assert confirmed.value.status == 200
        assert confirmed.value.request.all_headers()['origin'] == origin
        assert confirmed.value.json()['login_required'] is True
        expect(page.get_by_role('status')).to_have_text('注册成功。请单独登录以使用账号。')
        assert context.cookies(origin) == []
        assert page.evaluate('() => [localStorage.length, sessionStorage.length]') == [0, 0]
        assert errors == []
        with transaction() as conn:
            assert conn.execute('SELECT count(*) AS n FROM accounts').fetchone()['n'] == 1
            accepted = conn.execute(
                'SELECT document_id, method FROM legal_acceptances WHERE intent_id = %s',
                (intent_id,),
            ).fetchall()
            assert {(str(row['document_id']), row['method']) for row in accepted} == {
                (current_terms, 'explicit'), (privacy, 'explicit'),
            }
            assert conn.execute('SELECT count(*) AS n FROM command_receipts').fetchone()['n'] == 1
            assert conn.execute(
                "SELECT count(*) AS n FROM domain_outbox WHERE event_type = 'AccountCreated'"
            ).fetchone()['n'] == 1
            assert conn.execute('SELECT count(*) AS n FROM auth_sessions').fetchone()['n'] == 0
        print(f'Chromium {browser.version}: registration page opened published text, required fresh consent, created no session')


def test_registration_receipt_links_to_manual_login(service, tmp_path, registration_dist, session_dist):
    challenges, _, inbox = service
    policy()
    email = 'registration-page-login@example.invalid'
    password = 'a strong synthetic password'
    with identity_browser(
        challenges, Registration(challenges), tmp_path,
        registration_dist=registration_dist, session_dist=session_dist,
    ) as (browser, origin):
        context, page = open_registration_page(browser, origin)
        link = page.get_by_role('link', name='前往登录')
        expect(link).to_have_count(0)
        intent_id = verify_email_on_page(page, origin, inbox, email)
        expect(link).to_have_count(0)
        confirm_url = f'{origin}/api/v1/auth/registration-intents/{intent_id}/confirm'
        login_url = f'{origin}/api/v1/auth/login'
        list_url = f'{origin}/api/v1/me/sessions'
        api_requests = []

        def record_api_request(request):
            if urlsplit(request.url).path.startswith('/api/'):
                api_requests.append((request.method, request.url))

        page.on('request', record_api_request)

        page.get_by_role('checkbox', name='我同意用户协议').check()
        page.get_by_label('设置密码').fill(password)
        with page.expect_response(confirm_url) as confirmed:
            page.get_by_role('button', name='创建账号').click()
        assert confirmed.value.status == 200
        assert confirmed.value.json()['login_required'] is True
        assert 'set-cookie' not in confirmed.value.headers
        expect(page.get_by_role('heading', name='账号已创建')).to_be_visible()
        expect(link).to_have_attribute('href', '/identity-a5/session/')
        assert context.cookies(origin) == []
        assert page.evaluate('() => [localStorage.length, sessionStorage.length]') == [0, 0]
        with transaction() as conn:
            assert conn.execute('SELECT count(*) AS n FROM accounts').fetchone()['n'] == 1
            assert conn.execute('SELECT count(*) AS n FROM auth_sessions').fetchone()['n'] == 0

        link.click()
        expect(page).to_have_url(f'{origin}/identity-a5/session/')
        expect(page.get_by_role('heading', name='邮箱登录')).to_be_visible()
        identifier_input = page.get_by_label('邮箱', exact=True)
        password_input = page.get_by_label('密码')
        expect(identifier_input).to_have_value('')
        expect(password_input).to_have_value('')
        assert page.evaluate('() => [localStorage.length, sessionStorage.length]') == [0, 0]
        assert context.cookies(origin) == []
        assert api_requests == [('POST', confirm_url)]
        with transaction() as conn:
            for table in ('devices', 'auth_sessions', 'access_credentials', 'refresh_credentials'):
                assert conn.execute(f'SELECT count(*) AS n FROM {table}').fetchone()['n'] == 0

        identifier_input.fill(email)
        password_input.fill(password)
        with page.expect_response(login_url) as logged, page.expect_response(list_url) as listed:
            page.get_by_role('button', name='登录').click()
        assert logged.value.status == listed.value.status == 200
        session_id = logged.value.json()['session_id']
        assert [item['id'] for item in listed.value.json()['items']] == [session_id]
        expect(page.get_by_role('list', name='设备会话列表').get_by_role('listitem')).to_have_count(1)
        assert api_requests == [('POST', confirm_url), ('POST', login_url), ('GET', list_url)]
        with transaction() as conn:
            rows = conn.execute('SELECT id FROM auth_sessions').fetchall()
            assert [str(row['id']) for row in rows] == [session_id]
        print(f'Chromium {browser.version}: registration receipt and navigation created no session; manual login created one and read its device list')


def test_registration_page_blocks_when_published_documents_are_missing(service, tmp_path, registration_dist):
    challenges, _, _ = service
    with identity_browser(
        challenges, Registration(challenges), tmp_path, registration_dist=registration_dist,
    ) as (browser, origin):
        _, page = open_registration_page(browser, origin)
        expect(page.get_by_role('alert')).to_have_text('暂时无法读取完整协议。')
        expect(page.get_by_role('button', name='获取验证码')).to_have_count(0)
        expect(page.get_by_role('button', name='重新读取协议')).to_be_visible()
        print(f'Chromium {browser.version}: registration page blocked while required legal content was unavailable')


@pytest.mark.parametrize('fault', ['lost', 'malformed'])
def test_registration_page_retries_the_same_confirmation_after_response_failure(
    service, tmp_path, registration_dist, fault,
):
    from hashlib import sha256

    challenges, _, inbox = service
    policy()
    with identity_browser(
        challenges, Registration(challenges), tmp_path, registration_dist=registration_dist,
    ) as (browser, origin):
        context, page = open_registration_page(browser, origin)
        intent_id = verify_email_on_page(page, origin, inbox, 'registration-page-retry@example.invalid')
        confirm_url = f'{origin}/api/v1/auth/registration-intents/{intent_id}/confirm'
        first_request = []

        def interrupt_committed_response(route):
            body = sha256(route.request.post_data_buffer).hexdigest()
            key = route.request.all_headers()['idempotency-key']
            response = route.fetch()
            try:
                first_request.append((response.status, body, key, response.json()))
                if fault == 'malformed':
                    route.fulfill(response=response, body='{', content_type='application/json')
                else:
                    route.abort()
            finally:
                response.dispose()

        page.route(confirm_url, interrupt_committed_response, times=1)
        page.get_by_role('checkbox', name='我同意用户协议').check()
        page.get_by_label('设置密码').fill('a strong synthetic password')
        page.get_by_role('button', name='创建账号').click()
        expect(page.get_by_role('alert')).to_have_text('暂未收到注册确认。重试将提交同一确认请求。')
        assert len(first_request) == 1 and first_request[0][0] == 200
        expect(page.get_by_label('设置密码')).to_have_count(0)
        assert context.cookies(origin) == []
        with transaction() as conn:
            assert conn.execute('SELECT count(*) AS n FROM command_receipts').fetchone()['n'] == 1

        with page.expect_response(confirm_url) as retried:
            page.get_by_role('button', name='重试确认').click()
        assert retried.value.status == 200
        assert sha256(retried.value.request.post_data_buffer).hexdigest() == first_request[0][1]
        assert retried.value.request.all_headers()['idempotency-key'] == first_request[0][2]
        assert retried.value.json() == first_request[0][3]
        expect(page.get_by_role('status')).to_have_text('注册成功。请单独登录以使用账号。')
        with transaction() as conn:
            for table in ('accounts', 'legal_acceptances', 'command_receipts', 'domain_outbox'):
                assert conn.execute(f'SELECT count(*) AS n FROM {table}').fetchone()['n'] == 1
            assert conn.execute('SELECT count(*) AS n FROM auth_sessions').fetchone()['n'] == 0
        assert context.cookies(origin) == []
        print(f'Chromium {browser.version}: registration page recovered one receipt after a {fault} response')


def test_registration_page_retries_legal_pagination_after_second_page_interruption(
    service, tmp_path, registration_dist,
):
    challenges, _, _ = service
    documents = seed_paginated_legal_documents()
    with identity_browser(
        challenges, Registration(challenges), tmp_path, registration_dist=registration_dist,
    ) as (browser, origin):
        page = browser.new_context(ignore_https_errors=True).new_page()
        endpoint = f'{origin}/api/v1/auth/legal-documents'

        def is_continuation(url):
            return url.startswith(f'{endpoint}?cursor=')

        page.route(is_continuation, lambda route: route.abort(), times=1)
        page.goto(f'{origin}/identity-a5/registration/')
        expect(page.get_by_role('alert')).to_have_text('暂时无法读取完整协议。')
        expect(page.get_by_role('link')).to_have_count(0)
        expect(page.get_by_role('button', name='获取验证码')).to_have_count(0)

        with page.expect_response(endpoint) as first, page.expect_response(
            lambda response: is_continuation(response.url),
        ) as last:
            page.get_by_role('button', name='重新读取协议').click()
        assert first.value.status == last.value.status == 200
        first_page = first.value.json()
        last_page = last.value.json()
        assert len(first_page['items']) == 50
        assert len(last_page['items']) == 1
        assert last_page['next_cursor'] is None
        assert parse_qs(urlsplit(last.value.url).query) == {'cursor': [first_page['next_cursor']]}
        links = page.get_by_role('link')
        expect(links).to_have_count(51)
        assert set(links.evaluate_all("links => links.map(link => link.getAttribute('href'))")) == {
            document['content_ref'] for document in documents
        }
        expect(page.get_by_role('button', name='获取验证码')).to_be_enabled()
        print(f'Chromium {browser.version}: registration page recovered both legal pages after second-page interruption')


def test_registration_page_requests_new_code_after_verification_response_is_lost(
    service, tmp_path, registration_dist,
):
    from datetime import timedelta

    challenges, now, inbox = service
    email = 'registration-page-verify-recovery@example.invalid'
    policy()
    with identity_browser(
        challenges, Registration(challenges), tmp_path, registration_dist=registration_dist,
    ) as (browser, origin):
        context, page = open_registration_page(browser, origin)
        page.get_by_label('邮箱', exact=True).fill(email)
        with page.expect_response(f'{origin}/api/v1/auth/challenges') as issued:
            page.get_by_role('button', name='获取验证码').click()
        first_challenge = issued.value.json()['challenge_id']
        endpoint = f'{origin}/api/v1/auth/challenges/{first_challenge}/verify'
        upstream_statuses = []

        def withhold_verification_response(route):
            response = route.fetch()
            try:
                upstream_statuses.append(response.status)
            finally:
                response.dispose()
                route.abort()

        page.route(endpoint, withhold_verification_response, times=1)
        page.get_by_label('邮箱验证码').fill(inbox[first_challenge])
        page.get_by_role('button', name='验证邮箱').click()
        expect(page.get_by_role('alert')).to_have_text('无法确认验证码状态，请重新获取验证码。', timeout=5000)
        expect(page.get_by_label('邮箱验证码')).to_have_count(0)
        expect(page.get_by_label('邮箱', exact=True)).to_have_value(email)
        assert upstream_statuses == [200]
        with transaction() as conn:
            assert conn.execute(
                'SELECT status FROM verification_challenges WHERE id = %s', (first_challenge,),
            ).fetchone()['status'] == 'verified'
            assert conn.execute('SELECT count(*) AS n FROM registration_intents').fetchone()['n'] == 0

        now[0] += timedelta(seconds=61)
        new_intent = verify_email_on_page(page, origin, inbox, email)
        expect(page.get_by_label('设置密码')).to_be_visible()
        with transaction() as conn:
            assert conn.execute("""
                SELECT challenge_id FROM registration_intents WHERE id = %s
            """, (new_intent,)).fetchone()['challenge_id'] != first_challenge
            assert conn.execute('SELECT count(*) AS n FROM registration_intents').fetchone()['n'] == 1
            assert conn.execute('SELECT count(*) AS n FROM accounts').fetchone()['n'] == 0
            assert conn.execute('SELECT count(*) AS n FROM auth_sessions').fetchone()['n'] == 0
        assert context.cookies(origin) == []
        print(f'Chromium {browser.version}: lost verification response recovered using a fresh challenge')


def test_registration_page_checks_uncertain_delivery_without_resending(
    service, tmp_path, registration_dist,
):
    challenges, _, _ = service
    provider_calls = []
    policy()

    def interrupt_delivery(challenge_id, target, code):
        provider_calls.append(challenge_id)
        raise RuntimeError('synthetic delivery outcome unavailable')

    challenges.adapter.receiver = interrupt_delivery
    with identity_browser(
        challenges, Registration(challenges), tmp_path, registration_dist=registration_dist,
    ) as (browser, origin):
        context, page = open_registration_page(browser, origin)
        email = page.get_by_label('邮箱', exact=True)
        email.fill('registration-delivery-status@example.invalid')
        endpoint = f'{origin}/api/v1/auth/challenges'
        with page.expect_response(endpoint) as issued:
            page.get_by_role('button', name='获取验证码').click()
        assert issued.value.status == 200
        first = issued.value.json()
        assert first['state'] == 'delivery_unknown'
        expect(page.get_by_role('alert')).to_have_text('暂无法确认验证码是否送达。请检查邮箱后查询投递状态。')
        expect(page.get_by_label('邮箱验证码')).to_have_count(0)

        email.fill('Registration-delivery-status@example.invalid')
        expect(page.get_by_role('button', name='获取验证码')).to_be_enabled()
        email.fill('registration-delivery-status@EXAMPLE.INVALID')
        check_delivery = page.get_by_role('button', name='查询投递状态')
        expect(check_delivery).to_be_enabled()
        with page.expect_response(endpoint) as checked:
            check_delivery.click()
        assert checked.value.status == 200
        assert checked.value.json() == first
        assert provider_calls == [first['challenge_id']]
        with transaction() as conn:
            assert conn.execute('SELECT count(*) AS n FROM verification_deliveries').fetchone()['n'] == 1
            assert conn.execute('SELECT count(*) AS n FROM registration_intents').fetchone()['n'] == 0
        assert context.cookies(origin) == []
        print(f'Chromium {browser.version}: unknown delivery checked twice with a single provider invocation')


def test_session_page_logs_in_and_displays_only_its_account_sessions(service, tmp_path, session_dist):
    from collections import Counter
    from datetime import timedelta
    from backend.security import PasswordKDF

    challenges, now, inbox = service
    registration = Registration(challenges)
    document_id = str(policy())
    account_a = 'session-page-a@example.invalid'
    account_b = 'session-page-b@example.invalid'
    password = 'a strong synthetic password'
    kdf = PasswordKDF()
    for email in (account_a, account_b):
        challenge = challenges.issue({'purpose': 'registration', 'channel': 'email', 'target': email}, 'page-issue')
        challenge_id = challenge['challenge_id']
        verified = challenges.verify(challenge_id, inbox[challenge_id])
        intent = registration.intent(verified['verification_ticket'])
        registration.confirm(intent['intent_id'], {
            'intent_ticket': intent['intent_ticket'],
            'accepted_document_ids': [document_id],
            'new_password': password,
        }, 'page-confirm', kdf)

    with identity_browser(challenges, registration, tmp_path, session_dist=session_dist) as (browser, origin):
        contexts = [browser.new_context(ignore_https_errors=True) for _ in range(3)]
        pages = [context.new_page() for context in contexts]
        sessions_url = f'{origin}/api/v1/me/sessions'
        login_url = f'{origin}/api/v1/auth/login'
        auditable_requests = []
        for page, context in zip(pages, contexts):
            page.on('request', lambda request: auditable_requests.append(request.url))
            page.goto(f'{origin}/identity-a5/session/')
            expect(page.get_by_role('heading', name='邮箱登录')).to_be_visible()
            expect(page.get_by_role('list', name='设备会话列表')).to_have_count(0)
            assert context.cookies(origin) == []
        assert login_url not in auditable_requests and sessions_url not in auditable_requests

        first_page = pages[0]
        first_page.get_by_label('邮箱', exact=True).fill(account_a)
        first_page.get_by_label('密码').fill('incorrect synthetic password')
        with first_page.expect_response(login_url) as denied:
            first_page.get_by_role('button', name='登录').click()
        assert denied.value.status == 401
        expect(first_page.get_by_role('alert')).to_have_text('邮箱或密码不正确。')
        expect(first_page.get_by_label('密码')).to_have_value('')
        assert sessions_url not in auditable_requests
        assert contexts[0].cookies(origin) == []

        session_ids = []
        snapshots = []
        for page, email in zip(pages, (account_a, account_a, account_b)):
            now[0] += timedelta(minutes=1)
            page.get_by_label('邮箱', exact=True).fill(email)
            page.get_by_label('密码').fill(password)
            with page.expect_response(login_url) as logged, page.expect_response(sessions_url) as listed:
                page.get_by_role('button', name='登录').click()
            assert logged.value.status == listed.value.status == 200
            assert logged.value.request.all_headers()['origin'] == origin
            assert set(logged.value.json()) == {'session_id', 'access_token', 'expires_at'}
            session_ids.append(logged.value.json()['session_id'])
            snapshots.append(listed.value.json()['items'])
            expect(page.get_by_label('密码')).to_have_count(0)
            expect(page.get_by_role('heading', name='设备会话')).to_be_visible()
            assert page.evaluate('() => localStorage.length === 0 && sessionStorage.length === 0')
            assert page.evaluate("() => !document.cookie.includes('__Host-yanshi-refresh=')")

        first_a, second_a, only_b = session_ids
        assert len(set(session_ids)) == 3
        with first_page.expect_response(sessions_url) as reloaded:
            first_page.get_by_role('button', name='刷新列表').click()
        assert reloaded.value.status == 200
        assert reloaded.value.headers['cache-control'] == 'no-store'
        snapshots[0] = reloaded.value.json()['items']

        expected = ({first_a, second_a}, {first_a, second_a}, {only_b})
        fields = {'id', 'authenticated_at', 'expires_at', 'revision', 'status'}
        for page, context, items, own, current in zip(pages, contexts, snapshots, expected, session_ids):
            assert {item['id'] for item in items} == own
            assert all(set(item) == fields and item['revision'] == '0' for item in items)
            rows = page.get_by_role('list', name='设备会话列表').get_by_role('listitem')
            expect(rows).to_have_count(len(own))
            current_row = rows.filter(has_text='当前会话')
            expect(current_row).to_have_count(1)
            expect(rows.filter(has_text='其他会话')).to_have_count(len(own) - 1)
            current_item = next(item for item in items if item['id'] == current)
            expect(current_row.locator('time').nth(0)).to_have_attribute('datetime', current_item['authenticated_at'])
            expect(current_row.locator('time').nth(1)).to_have_attribute('datetime', current_item['expires_at'])
            assert not any(session_id in page.locator('body').inner_text() for session_id in session_ids)
            cookie_flags = {
                cookie['name']: (cookie['httpOnly'], cookie['secure'], cookie['sameSite'], cookie['path'])
                for cookie in context.cookies(origin)
            }
            assert cookie_flags == {
                '__Host-yanshi-refresh': (True, True, 'Strict', '/'),
                '__Host-yanshi-csrf': (False, True, 'Strict', '/'),
            }

        with transaction() as conn:
            roots = conn.execute('SELECT id, principal_id FROM auth_sessions').fetchall()
            assert {str(row['id']) for row in roots} == set(session_ids)
            sessions_per_account = Counter(row['principal_id'] for row in roots)
            assert sorted(sessions_per_account.values()) == [1, 2]
            families = conn.execute("""
                SELECT session_id, family_id FROM refresh_credentials WHERE parent_id IS NULL
            """).fetchall()
            assert {str(row['session_id']) for row in families} == set(session_ids)
            assert len({row['family_id'] for row in families}) == 3
            assert conn.execute("""
                SELECT count(*) AS n FROM access_credentials
                WHERE expires_at > issued_at AND expires_at <= issued_at + interval '600 seconds'
            """).fetchone()['n'] == 3
        print(f'Chromium {browser.version}: session page showed A two sessions and B one, marked current session, exposed no credentials')


@pytest.mark.parametrize('lost_response', [False, True], ids=['confirmed', 'lost-response'])
def test_session_page_logs_out_only_the_current_session(service, tmp_path, session_dist, lost_response):
    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'session-page-logout-confirm', kdf)
    with identity_browser(service[0], registration, tmp_path, session_dist=session_dist) as (browser, origin):
        contexts = [browser.new_context(ignore_https_errors=True) for _ in range(2)]
        pages = [context.new_page() for context in contexts]
        sessions_url = f'{origin}/api/v1/me/sessions'
        login_url = f'{origin}/api/v1/auth/login'
        session_ids = []

        for page in pages:
            page.goto(f'{origin}/identity-a5/session/')
            page.get_by_label('邮箱', exact=True).fill('Student@example.invalid')
            page.get_by_label('密码').fill(data['new_password'])
            with page.expect_response(login_url) as logged, page.expect_response(sessions_url) as listed:
                page.get_by_role('button', name='登录').click()
            assert logged.value.status == listed.value.status == 200
            session_ids.append(logged.value.json()['session_id'])

        departing, other = pages
        current_id, other_id = session_ids
        endpoint = f'{sessions_url}/{current_id}/revoke'
        upstream_statuses = []

        if lost_response:
            def withhold_response(route):
                upstream = route.fetch()
                try:
                    upstream_statuses.append(upstream.status)
                finally:
                    upstream.dispose()
                    route.abort()

            departing.route(endpoint, withhold_response, times=1)

        with departing.expect_request(endpoint) as outgoing:
            departing.get_by_role('button', name='退出当前会话').click()
        request = outgoing.value
        assert request.post_data_json == {'expected_revision': '0'}
        if lost_response:
            expect(departing.get_by_role('alert')).to_have_text('已清除本地会话，但未收到服务端退出确认。')
            assert upstream_statuses == [200]
            expect(departing.get_by_text('当前会话已退出。', exact=True)).to_have_count(0)
        else:
            expect(departing.get_by_role('status')).to_have_text('当前会话已退出。')
            assert request.response().status == 200
            assert request.response().json()['data']['revoked'] is True
            assert contexts[0].cookies(origin) == []

        expect(departing.get_by_role('heading', name='邮箱登录')).to_be_visible()
        expect(departing.get_by_role('list', name='设备会话列表')).to_have_count(0)
        expect(departing.get_by_role('button', name='退出当前会话')).to_have_count(0)
        assert departing.evaluate('() => localStorage.length === 0 && sessionStorage.length === 0')

        headers = request.all_headers()
        old_access = {'Authorization': headers['authorization']}
        assert contexts[0].request.get(sessions_url, headers=old_access).status == 401
        assert contexts[0].request.post(endpoint, headers={
            **old_access, 'Origin': origin, 'Idempotency-Key': headers['idempotency-key'],
        }, data={'expected_revision': '0'}).status == 401

        with other.expect_response(sessions_url) as retained:
            other.get_by_role('button', name='刷新列表').click()
        assert retained.value.status == 200
        assert {item['id']: item['status'] for item in retained.value.json()['items']} == {
            current_id: 'revoked', other_id: 'active',
        }
        current_row = other.get_by_role('listitem').filter(has_text='当前会话')
        expect(current_row.get_by_text('有效', exact=True)).to_be_visible()

        with transaction() as conn:
            events = conn.execute("""
                SELECT aggregate_id FROM domain_outbox WHERE event_type = 'SessionRevoked'
            """).fetchall()
            assert [str(event['aggregate_id']) for event in events] == [current_id]
            roots = conn.execute('SELECT id, status FROM auth_sessions').fetchall()
            assert {str(row['id']): row['status'] for row in roots} == {
                current_id: 'revoked', other_id: 'active',
            }
        outcome = 'unconfirmed to the browser' if lost_response else 'confirmed with cookies cleared'
        print(f'Chromium {browser.version}: current logout {outcome}; one revoke event; second session active')


@pytest.mark.parametrize('stale_revision', [False, True], ids=['confirmed', 'stale-revision'])
def test_session_page_revokes_other_device_after_confirmation(service, tmp_path, session_dist, stale_revision):
    from hashlib import sha256

    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'session-page-other-device-confirm', kdf)
    with identity_browser(service[0], registration, tmp_path, session_dist=session_dist) as (browser, origin):
        contexts = [browser.new_context(ignore_https_errors=True) for _ in range(2)]
        pages = [context.new_page() for context in contexts]
        sessions_url = f'{origin}/api/v1/me/sessions'
        login_url = f'{origin}/api/v1/auth/login'
        session_ids = []
        for page in pages:
            page.goto(f'{origin}/identity-a5/session/')
            page.get_by_label('邮箱', exact=True).fill('Student@example.invalid')
            page.get_by_label('密码').fill(data['new_password'])
            with page.expect_response(login_url) as logged, page.expect_response(sessions_url) as listed:
                page.get_by_role('button', name='登录').click()
            assert logged.value.status == listed.value.status == 200
            session_ids.append(logged.value.json()['session_id'])

        caller, target = pages
        caller_id, target_id = session_ids
        endpoint = f'{sessions_url}/{target_id}/revoke'
        revoke_requests = []
        caller.on('request', lambda request: revoke_requests.append(request.url) if request.url == endpoint else None)
        caller_cookies = {
            cookie['name']: sha256(cookie['value'].encode()).hexdigest() for cookie in contexts[0].cookies(origin)
        }
        with caller.expect_response(sessions_url) as refreshed:
            caller.get_by_role('button', name='刷新列表').click()
        assert refreshed.value.status == 200
        row = caller.get_by_role('listitem').filter(has_text='其他会话')
        action = row.get_by_role('button', name='撤销此设备')
        confirmation = caller.get_by_role('group', name='确认撤销另一设备')
        action.click()
        expect(confirmation).to_be_visible()
        confirmation.get_by_role('button', name='取消撤销').click()
        expect(confirmation).to_have_count(0)
        assert revoke_requests == []
        expect(row.get_by_text('有效', exact=True)).to_be_visible()

        if stale_revision:
            with transaction() as conn:
                conn.execute('UPDATE auth_sessions SET revision=revision+1 WHERE id=%s', (target_id,))
            action.click()
            with caller.expect_response(endpoint) as rejected, caller.expect_response(sessions_url) as reread:
                confirmation.get_by_role('button', name='确认撤销').click()
            assert rejected.value.status == 409
            assert rejected.value.json()['code'] == 'REVISION_CONFLICT'
            assert reread.value.status == 200
            assert next(item for item in reread.value.json()['items'] if item['id'] == target_id)['revision'] == '1'
            expect(caller.get_by_role('alert')).to_have_text('所选会话状态已更新，请核对后重新确认。')
            expect(confirmation).to_have_count(0)
            expect(row.get_by_text('有效', exact=True)).to_be_visible()
            assert len(revoke_requests) == 1
            with transaction() as conn:
                assert conn.execute("""
                    SELECT count(*) AS n FROM domain_outbox WHERE event_type = 'SessionRevoked'
                """).fetchone()['n'] == 0

        action.click()
        with caller.expect_response(endpoint) as confirmed, caller.expect_response(sessions_url) as after:
            confirmation.get_by_role('button', name='确认撤销').click()
        assert confirmed.value.status == 200
        assert confirmed.value.request.post_data_json == {'expected_revision': '1' if stale_revision else '0'}
        assert confirmed.value.json()['data']['revoked'] is True
        assert after.value.status == 200
        assert {item['id']: item['status'] for item in after.value.json()['items']} == {
            caller_id: 'active', target_id: 'revoked',
        }
        assert len(revoke_requests) == (2 if stale_revision else 1)
        expect(caller.get_by_role('status')).to_have_text('所选设备的会话已撤销。')
        expect(row.get_by_text('已撤销', exact=True)).to_be_visible()
        expect(caller.get_by_role('button', name='退出当前会话')).to_be_enabled()
        assert {
            cookie['name']: sha256(cookie['value'].encode()).hexdigest() for cookie in contexts[0].cookies(origin)
        } == caller_cookies

        with target.expect_response(sessions_url) as denied:
            target.get_by_role('button', name='刷新列表').click()
        assert denied.value.status == 401
        expect(target.get_by_role('heading', name='邮箱登录')).to_be_visible()
        expect(target.get_by_role('list', name='设备会话列表')).to_have_count(0)
        with transaction() as conn:
            events = conn.execute("""
                SELECT aggregate_id FROM domain_outbox WHERE event_type = 'SessionRevoked'
            """).fetchall()
            assert [str(event['aggregate_id']) for event in events] == [target_id]
            roots = conn.execute('SELECT id, status FROM auth_sessions').fetchall()
            assert {str(row['id']): row['status'] for row in roots} == {
                caller_id: 'active', target_id: 'revoked',
            }
        scenario = 'after a 409 and fresh confirmation' if stale_revision else 'after confirmation'
        print(f'Chromium {browser.version}: other device revoked {scenario}; current session remained active')


def sign_in_to_session_page(page, origin, password):
    page.goto(f'{origin}/identity-a5/session/')
    page.get_by_label('邮箱', exact=True).fill('Student@example.invalid')
    page.get_by_label('密码').fill(password)
    with page.expect_response(f'{origin}/api/v1/auth/login') as logged, page.expect_response(
        f'{origin}/api/v1/me/sessions',
    ) as listed:
        page.get_by_role('button', name='登录').click()
    assert logged.value.status == listed.value.status == 200
    expect(page.get_by_role('heading', name='设备会话')).to_be_visible()
    return logged.value.json()['session_id']


NGINX_IMAGE = 'nginx@sha256:30f1c0d78e0ad60901648be663a710bdadf19e4c10ac6782c235200619158284'
PROXY_FIXTURE = Path(__file__).with_name('fixtures') / 'a5-entry-proxy.nginx.conf'
PROXY_HOSTS = ('a5-entry.test', 'legacy-control.test')
LEGACY_EMAIL = 'legacy-control@example.invalid'
LEGACY_PASSWORD = 'SyntheticControl2026'


def wait_for_http(url, *, headers=None, status=200):
    with httpx.Client(verify=False, trust_env=False, timeout=1) as client:
        deadline = monotonic() + 12
        while monotonic() < deadline:
            try:
                if client.get(url, headers=headers).status_code == status:
                    return
            except httpx.TransportError:
                pass
            sleep(0.05)
    raise AssertionError(f'Expected status {status} from the loopback fixture at {url}')


@pytest.fixture
def entry_proxy_port():
    if os.environ.get('YANSHI_A5_PROXY_PREVIEW') != '1':
        pytest.skip('Set YANSHI_A5_PROXY_PREVIEW=1 and load the pinned Nginx image to run proxy checks')
    subprocess.run(['docker', 'image', 'inspect', NGINX_IMAGE], check=True, stdout=subprocess.DEVNULL)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


@contextmanager
def entry_proxy(tmp_path, port, upstream, *, legacy_upstream='http://127.0.0.1:1', legacy_dist=None):
    subprocess.run([
        'openssl', 'req', '-x509', '-nodes', '-newkey', 'rsa:2048',
        '-subj', '/CN=a5-entry.test', '-addext', 'subjectAltName=DNS:a5-entry.test,DNS:legacy-control.test',
        '-days', '1', '-keyout', str(tmp_path / 'edge.key'), '-out', str(tmp_path / 'edge.pem'),
    ], check=True, capture_output=True)
    config = tmp_path / 'nginx.conf'
    content = (
        PROXY_FIXTURE.read_text()
        .replace('__EDGE_PORT__', str(port))
        .replace('__A5_UPSTREAM__', upstream)
        .replace('__LEGACY_UPSTREAM__', legacy_upstream)
    )
    config.write_text(content)
    name = 'yanshi-a5-proxy-' + uuid4().hex
    command = [
        'docker', 'run', '--rm', '--pull=never', '--name', name, '--network=host',
        '--user', f'{os.getuid()}:{os.getgid()}', '--tmpfs', '/tmp',
        '--volume', f'{tmp_path}:/fixture:ro',
    ]
    if legacy_dist is not None:
        command.extend(['--volume', f'{legacy_dist}:/legacy-dist:ro'])
    command.extend(['--entrypoint', 'nginx', NGINX_IMAGE, '-c', '/fixture/nginx.conf', '-g', 'daemon off;'])
    loopback_login = f'https://127.0.0.1:{port}/login'
    host_header = {'Host': PROXY_HOSTS[0]}

    def worker_pids():
        rows = subprocess.check_output(['docker', 'exec', name, 'ps', '-o', 'pid,args'], text=True)
        return {row.split()[0] for row in rows.splitlines() if 'nginx: worker process' in row}

    def disable_preview():
        previous_workers = worker_pids()
        assert previous_workers, 'The proxy had no active workers before rollback'
        before, _, tail = content.partition('    # BEGIN A5 PREVIEW')
        _, _, after = tail.partition('    # END A5 PREVIEW')
        config.write_text(before + after)
        reload_command = ['docker', 'exec', name, 'nginx', '-c', '/fixture/nginx.conf']
        subprocess.run([*reload_command, '-t'], check=True, capture_output=True)
        subprocess.run([*reload_command, '-s', 'reload'], check=True, capture_output=True)
        deadline = monotonic() + 8
        while worker_pids() & previous_workers:
            assert monotonic() < deadline, 'Pre-rollback proxy workers did not drain'
            sleep(0.05)
        wait_for_http(loopback_login, headers=host_header, status=404)

    with (tmp_path / 'nginx.log').open('w') as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            wait_for_http(loopback_login, headers=host_header)
            rules = ', '.join(f'MAP {host} 127.0.0.1' for host in PROXY_HOSTS)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path='/usr/bin/chromium',
                    args=[f'--host-resolver-rules={rules}', '--no-proxy-server'],
                )
                try:
                    yield browser, disable_preview
                finally:
                    browser.close()
        finally:
            subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=10)
            process.wait(timeout=10)


def fetch_through_browser(page, path, *, method='GET'):
    with page.expect_response(lambda r: urlsplit(r.url).path == path and r.request.method == method) as received:
        page.evaluate("""([path, method]) => {
            const options = { method, cache: 'no-store' }
            if (method === 'POST') {
                options.headers = { 'Content-Type': 'application/json' }
                options.body = '{}'
            }
            return fetch(path, options).then(response => response.status)
        }""", [path, method])
    return received.value


def test_a5_entry_proxy_registration_login_refresh_and_upstream_failure(
    service, tmp_path, entry_proxy_port, registration_dist, session_dist,
):
    challenges, _, inbox = service
    policy()
    origin = f'https://a5-entry.test:{entry_proxy_port}'
    password = 'a strong synthetic password'
    email = 'proxy-preview@example.invalid'
    with identity_upstream(
        challenges, Registration(challenges), tmp_path, registration_dist=registration_dist,
        session_dist=session_dist, public_origin=origin,
    ) as (upstream, stop_upstream), entry_proxy(tmp_path, entry_proxy_port, upstream) as (browser, _):
        context, page = open_registration_page(browser, origin)
        direct = context.new_page()
        assert direct.goto(f'{origin}/login').status == 200
        expect(direct.get_by_role('heading', name='邮箱登录')).to_be_visible()
        direct.close()
        intent_id = verify_email_on_page(page, origin, inbox, email)
        confirm_url = f'{origin}/api/v1/auth/registration-intents/{intent_id}/confirm'
        login_url = f'{origin}/api/v1/auth/login'
        refresh_url = f'{origin}/api/v1/auth/refresh'
        list_url = f'{origin}/api/v1/me/sessions'
        page.get_by_role('checkbox', name='我同意用户协议').check()
        page.get_by_label('设置密码').fill(password)
        with page.expect_response(confirm_url) as captured:
            page.get_by_role('button', name='创建账号').click()
        assert captured.value.status == 200
        assert captured.value.json()['login_required'] is True
        assert context.cookies(origin) == []
        with transaction() as conn:
            assert conn.execute('SELECT count(*) AS n FROM auth_sessions').fetchone()['n'] == 0

        with page.expect_response(
            lambda r: r.url.startswith(f'{origin}/identity-a5/session/assets/') and r.request.resource_type == 'script',
        ) as asset:
            page.get_by_role('link', name='前往登录').click()
        assert asset.value.status == 200
        expect(page).to_have_url(f'{origin}/login')
        expect(page.get_by_role('heading', name='邮箱登录')).to_be_visible()
        expect(page.get_by_label('邮箱', exact=True)).to_have_value('')
        expect(page.get_by_label('密码')).to_have_value('')
        assert context.cookies(origin) == []
        with transaction() as conn:
            assert conn.execute('SELECT count(*) AS n FROM auth_sessions').fetchone()['n'] == 0

        page.get_by_label('邮箱', exact=True).fill(email)
        page.get_by_label('密码').fill(password)
        with page.expect_response(login_url) as logged, page.expect_response(list_url) as listed:
            page.get_by_role('button', name='登录').click()
        assert logged.value.status == listed.value.status == 200
        session_id = logged.value.json()['session_id']
        before = session_cookie_state(context, origin)
        assert {key: value[1:] for key, value in before.items()} == {
            '__Host-yanshi-refresh': (True, True, 'Strict', '/'),
            '__Host-yanshi-csrf': (False, True, 'Strict', '/'),
        }
        assert all('domain=' not in header.lower() for header in logged.value.header_values('set-cookie'))
        rejected = fetch_through_browser(page, '/api/v1/auth/refresh', method='POST')
        assert rejected.status == 401
        assert session_cookie_state(context, origin) == before
        page.reload()
        with page.expect_response(refresh_url) as refreshed:
            page.get_by_role('button', name='恢复会话').click()
        assert refreshed.value.status == 200
        assert refreshed.value.json()['session_id'] == session_id
        assert refreshed.value.request.all_headers()['origin'] == origin
        assert 'x-csrf-token' in refreshed.value.request.all_headers()
        assert session_cookie_state(context, origin) != before
        expect(page.get_by_role('heading', name='设备会话')).to_be_visible()
        for path in ('/identity-a5/session/assets/missing.js', '/api/v1/auth/me', '/api/v1/sync/records', '/sw.js'):
            blocked = fetch_through_browser(page, path)
            assert blocked.status == 404
            assert blocked.headers['cache-control'] == 'no-store'

        revoke_url = f'{list_url}/{session_id}/revoke'
        with page.expect_response(revoke_url) as revoked:
            page.get_by_role('button', name='退出当前会话').click()
        assert revoked.value.status == 200
        expect(page.get_by_role('heading', name='邮箱登录')).to_be_visible()
        assert context.cookies(origin) == []
        with transaction() as conn:
            assert conn.execute('SELECT status FROM auth_sessions').fetchall() == [{'status': 'revoked'}]

        page.get_by_label('邮箱', exact=True).fill(email)
        page.get_by_label('密码').fill(password)
        with page.expect_response(login_url) as second_login:
            page.get_by_role('button', name='登录').click()
        assert second_login.value.status == 200
        second_id = second_login.value.json()['session_id']
        expect(page.get_by_role('heading', name='设备会话')).to_be_visible()
        cookies_before_failure = session_cookie_state(context, origin)
        stop_upstream()
        with page.expect_response(refresh_url) as failed:
            page.get_by_role('button', name='刷新当前会话').click()
        assert failed.value.status == 502
        assert failed.value.headers['cache-control'] == 'no-store'
        assert not failed.value.header_values('set-cookie')
        expect(page.get_by_role('alert')).to_have_text('未收到会话刷新确认，请重新登录。')
        expect(page.get_by_role('heading', name='邮箱登录')).to_be_visible()
        assert session_cookie_state(context, origin) == cookies_before_failure
        with transaction() as conn:
            roots = conn.execute('SELECT id::text, status FROM auth_sessions').fetchall()
            assert {row['id']: row['status'] for row in roots} == {session_id: 'revoked', second_id: 'active'}
        print(f'Nginx {NGINX_IMAGE}, Chromium {browser.version}: /login, registration, CSRF, restore, logout, 404 and 502 passed')


LEGACY_CONTROL_APP = """
from pathlib import Path
from secrets import token_hex
import socket
import sys

import uvicorn
from app.config import Settings
from app.database import Base
from app.main import create_app
from app.models import User
from app.modules.account.services.security import hash_password

descriptor, origin, email, password = sys.argv[1:]
config = Settings(
    _env_file=None, environment='test', database_url='sqlite:///legacy.sqlite',
    jwt_secret=token_hex(48), public_origin=origin, cors_origins=origin,
    auth_password_only=True, registration_open=False, mail_console=False,
    image_directory=Path('uploads'), mail_directory=Path('mail'),
)
app = create_app(config)
Base.metadata.create_all(app.state.engine)
with app.state.session_factory() as connection:
    connection.add(User(id=17, email=email, password_hash=hash_password(password),
                        nickname='合成旧账号', role='member', onboarding_state='done'))
    connection.commit()
with socket.socket(fileno=int(descriptor)) as listener:
    uvicorn.Server(uvicorn.Config(app, access_log=False, lifespan='off', log_level='warning')).run(sockets=[listener])
"""


@contextmanager
def legacy_control_app(tmp_path, python, origin):
    server_path = Path(__file__).resolve().parents[3] / 'server'
    with socket.socket() as listener, (tmp_path / 'legacy.log').open('w') as log:
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        descriptor = listener.fileno()
        upstream = f'http://127.0.0.1:{listener.getsockname()[1]}'
        process = subprocess.Popen(
            [python, '-c', LEGACY_CONTROL_APP, str(descriptor), origin, LEGACY_EMAIL, LEGACY_PASSWORD],
            pass_fds=(descriptor,), cwd=tmp_path, env={'PATH': os.defpath, 'PYTHONPATH': str(server_path)},
            stdout=log, stderr=subprocess.STDOUT,
        )
        listener.close()
        try:
            wait_for_http(upstream + '/health')
            yield upstream
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def test_a5_entry_proxy_preserves_legacy_account_during_rollback(service, tmp_path, entry_proxy_port, session_dist):
    legacy_python = os.environ.get('YANSHI_A5_LEGACY_PYTHON', sys.executable)
    dependencies = subprocess.run(
        [legacy_python, '-c', 'import fastapi, jwt, pydantic_settings, sqlalchemy, uvicorn'], capture_output=True,
    )
    if dependencies.returncode:
        pytest.skip('Set YANSHI_A5_LEGACY_PYTHON to the interpreter with locked legacy server dependencies')
    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'confirm-proxy-account', kdf)
    a5_origin = f'https://a5-entry.test:{entry_proxy_port}'
    legacy_origin = f'https://legacy-control.test:{entry_proxy_port}'
    legacy_dist = tmp_path / 'legacy-dist'
    web = Path(__file__).resolve().parents[3] / 'web'
    build = subprocess.run(
        ['npm', 'run', 'build', '--', '--outDir', str(legacy_dist)],
        cwd=web, capture_output=True, text=True,
    )
    assert build.returncode == 0, build.stderr
    with identity_upstream(service[0], registration, tmp_path, session_dist=session_dist,
                           public_origin=a5_origin) as (a5_upstream, _), legacy_control_app(
        tmp_path, legacy_python, legacy_origin,
    ) as legacy_upstream, entry_proxy(
        tmp_path, entry_proxy_port, a5_upstream, legacy_upstream=legacy_upstream, legacy_dist=legacy_dist,
    ) as (browser, disable_preview):
        context = browser.new_context(ignore_https_errors=True)
        legacy = context.new_page()
        legacy.goto(f'{legacy_origin}/login')
        expect(legacy.get_by_role('heading', name='欢迎回来')).to_be_visible()
        legacy.get_by_label('邮箱', exact=True).fill(LEGACY_EMAIL)
        legacy.get_by_label('密码', exact=True).fill(LEGACY_PASSWORD)
        with legacy.expect_response(f'{legacy_origin}/api/v1/auth/login') as captured:
            legacy.get_by_role('button', name='登录', exact=True).click()
        assert captured.value.status == 200
        assert captured.value.json()['data']['user']['id'] == 17
        legacy.wait_for_function("async () => (await indexedDB.databases()).some(db => db.name === 'yanshi_db_u17')")
        assert legacy.evaluate("() => JSON.parse(localStorage.getItem('yanshi:session')).id") == 17
        refresh_path = '/api/v1/auth/refresh'
        assert {c['name'] for c in context.cookies(legacy_origin + refresh_path)} == {'yanshi_refresh'}
        assert context.cookies(a5_origin + refresh_path) == []

        preview = context.new_page()
        sign_in_to_session_page(preview, a5_origin, data['new_password'])
        assert preview.url == a5_origin + '/login'
        assert {c['name'] for c in context.cookies(a5_origin + refresh_path)} == {
            '__Host-yanshi-refresh', '__Host-yanshi-csrf',
        }
        assert {c['name'] for c in context.cookies(legacy_origin + refresh_path)} == {'yanshi_refresh'}
        assert preview.evaluate('async () => localStorage.length === 0 && (await indexedDB.databases()).length === 0')
        assert fetch_through_browser(preview, '/api/v1/auth/me').status == 404
        assert fetch_through_browser(legacy, '/api/v1/me/sessions').status == 404

        disable_preview()
        assert fetch_through_browser(preview, '/login').status == 404
        with legacy.expect_response(f'{legacy_origin}/api/v1/auth/me') as me:
            legacy.reload()
        assert me.value.status == 200
        assert me.value.json()['data']['id'] == 17
        assert legacy.evaluate("() => JSON.parse(localStorage.getItem('yanshi:session')).id") == 17
        assert legacy.evaluate("async () => (await indexedDB.databases()).some(db => db.name === 'yanshi_db_u17')")
        print(f'Nginx {NGINX_IMAGE}, Chromium {browser.version}: legacy cookie, account partition and proxy rollback passed')


def session_cookie_state(context, origin):
    from hashlib import sha256

    return {
        cookie['name']: (sha256(cookie['value'].encode()).hexdigest(), cookie['httpOnly'],
                         cookie['secure'], cookie['sameSite'], cookie['path'])
        for cookie in context.cookies(origin)
    }


def test_session_page_refresh_rotates_credentials_without_extending_session(service, tmp_path, session_dist):
    from datetime import timedelta

    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'session-page-restore-confirm', kdf)
    with identity_browser(service[0], registration, tmp_path, session_dist=session_dist) as (browser, origin):
        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        session_id = sign_in_to_session_page(page, origin, data['new_password'])
        refresh_url = f'{origin}/api/v1/auth/refresh'
        sessions_url = f'{origin}/api/v1/me/sessions'
        previous_cookies = session_cookie_state(context, origin)
        refresh_requests = []
        page.on('request', lambda req: refresh_requests.append(req.url) if req.url == refresh_url else None)
        with transaction() as conn:
            original = conn.execute(
                'SELECT expires_at FROM auth_sessions WHERE id=%s', (session_id,),
            ).fetchone()['expires_at']

        page.reload()
        expect(page.get_by_role('heading', name='邮箱登录')).to_be_visible()
        expect(page.get_by_role('list', name='设备会话列表')).to_have_count(0)
        assert refresh_requests == []
        service[1][0] += timedelta(minutes=2)
        with page.expect_response(refresh_url) as rotated, page.expect_response(sessions_url) as listed:
            page.get_by_role('button', name='恢复会话').click()
        assert rotated.value.status == listed.value.status == 200
        assert rotated.value.json()['session_id'] == session_id
        assert rotated.value.request.all_headers()['origin'] == origin
        assert refresh_requests == [refresh_url]
        expect(page.get_by_role('status')).to_have_text('会话已刷新。')
        assert [item['id'] for item in listed.value.json()['items']] == [session_id]
        expect(page.get_by_role('listitem').get_by_text('当前会话')).to_be_visible()
        assert page.evaluate('() => localStorage.length === 0 && sessionStorage.length === 0')

        current_cookies = session_cookie_state(context, origin)
        assert set(current_cookies) == set(previous_cookies) == {'__Host-yanshi-refresh', '__Host-yanshi-csrf'}
        for name, flags in current_cookies.items():
            assert flags[0] != previous_cookies[name][0]
            assert flags[1:] == previous_cookies[name][1:]
        with transaction() as conn:
            assert conn.execute('SELECT expires_at FROM auth_sessions WHERE id=%s', (session_id,)).fetchone() == {
                'expires_at': original,
            }
            generations = conn.execute("""
                SELECT parent_id IS NULL AS root, consumed_at IS NOT NULL AS consumed
                FROM refresh_credentials WHERE session_id=%s ORDER BY root DESC
            """, (session_id,)).fetchall()
            assert generations == [{'root': True, 'consumed': True}, {'root': False, 'consumed': False}]
            assert conn.execute(
                'SELECT count(*) AS n FROM access_credentials WHERE session_id=%s', (session_id,),
            ).fetchone()['n'] == 2
        print(f'Chromium {browser.version}: explicit restore rotated both credentials on the same session and kept its deadline')


@pytest.mark.parametrize('fault', ['denied', 'lost-response'])
def test_session_page_refresh_failure_requires_password_login(service, tmp_path, session_dist, fault):
    from datetime import timedelta
    import ssl
    from urllib.request import Request, urlopen

    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'session-page-refresh-failure-confirm', kdf)
    with identity_browser(service[0], registration, tmp_path, session_dist=session_dist) as (browser, origin):
        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        session_id = sign_in_to_session_page(page, origin, data['new_password'])
        refresh_url = f'{origin}/api/v1/auth/refresh'
        sessions_url = f'{origin}/api/v1/me/sessions'
        before = session_cookie_state(context, origin)
        attempts = []
        page.on('request', lambda req: attempts.append(req.url) if req.url in (refresh_url, sessions_url) else None)
        refresh = page.get_by_role('button', name='刷新当前会话')
        if fault == 'lost-response':
            upstream_statuses = []

            def omit_response_and_cookies(route):
                recorded = route.request.all_headers()
                outgoing = Request(refresh_url, method='POST', data=route.request.post_data_buffer, headers={
                    header: recorded[header] for header in ('origin', 'cookie', 'x-csrf-token', 'content-type')
                })
                # The synthetic loopback certificates are self-signed. This connection owns no browser cookie jar.
                with urlopen(outgoing, timeout=5, context=ssl._create_unverified_context()) as upstream:
                    upstream_statuses.append(upstream.status)
                route.abort()

            page.route(refresh_url, omit_response_and_cookies, times=1)
            refresh.click()
            expect(page.get_by_role('alert')).to_have_text('未收到会话刷新确认，请重新登录。')
            assert upstream_statuses == [200]
            assert session_cookie_state(context, origin) == before
            with transaction() as conn:
                assert conn.execute("""
                    SELECT count(*) AS n FROM refresh_credentials WHERE session_id=%s AND consumed_at IS NOT NULL
                """, (session_id,)).fetchone()['n'] == 1
        else:
            service[1][0] += timedelta(days=31)
            with page.expect_response(refresh_url) as rejected:
                refresh.click()
            assert rejected.value.status == 401
            expect(page.get_by_role('alert')).to_have_text('会话无法恢复，请重新登录。')

        expect(page.get_by_role('heading', name='邮箱登录')).to_be_visible()
        expect(page.get_by_role('list', name='设备会话列表')).to_have_count(0)
        expect(page.get_by_role('button', name='恢复会话')).to_have_count(0)
        expect(page.get_by_label('密码', exact=True)).to_have_value('')
        assert attempts == [refresh_url]

        page.get_by_label('邮箱', exact=True).fill('Student@example.invalid')
        page.get_by_label('密码', exact=True).fill(data['new_password'])
        with page.expect_response(f'{origin}/api/v1/auth/login') as logged:
            page.get_by_role('button', name='登录').click()
        assert logged.value.status == 200
        assert logged.value.json()['session_id'] != session_id
        expect(page.get_by_role('heading', name='设备会话')).to_be_visible()
        expect(page.get_by_role('button', name='刷新当前会话')).to_be_enabled()
        assert attempts == [refresh_url, sessions_url]
        print(f'Chromium {browser.version}: {fault} cleared the page session without retrying; password login recovered')
