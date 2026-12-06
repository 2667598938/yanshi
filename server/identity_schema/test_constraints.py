"""Positive and negative database cases for the isolated A1 rules."""
import os
from pathlib import Path
import unittest

import test_schema


HERE = Path(__file__).resolve().parent
PRINCIPAL = '10000000-0000-4000-8000-000000000001'
OTHER_PRINCIPAL = '10000000-0000-4000-8000-000000000002'
IDENTITY = '10000000-0000-4000-8000-000000000003'
DEVICE = '10000000-0000-4000-8000-000000000004'
SESSION = '10000000-0000-4000-8000-000000000005'
PROVIDER = '10000000-0000-4000-8000-000000000006'
PROVIDER_VERSION = '10000000-0000-4000-8000-000000000007'
CHALLENGE = '10000000-0000-4000-8000-000000000008'
INTENT = '10000000-0000-4000-8000-000000000009'
ACCOUNT = '10000000-0000-4000-8000-00000000000a'
RECEIPT = '10000000-0000-4000-8000-00000000000b'
LEGAL = '10000000-0000-4000-8000-00000000000c'
NOW = '2026-03-07T17:00:00Z'
ABSOLUTE = '2026-04-06T17:00:00Z'
CHALLENGE_END = '2026-03-07T17:05:00Z'


@unittest.skipUnless(os.environ.get('IDENTITY_PG_TEST') == '1', 'requires disposable PostgreSQL')
class PostgreSQLConstraintTests(unittest.TestCase):
    sql = staticmethod(test_schema.PostgreSQLMigrationTests.sql)

    @classmethod
    def setUpClass(cls):
        if (os.environ.get('PGHOST') not in {'localhost', '127.0.0.1'}
                or os.environ.get('PGDATABASE') != 'yanshi_identity_test'
                or os.environ.get('PGUSER') != 'identity_test'):
            raise RuntimeError('Only the disposable loopback yanshi_identity_test database is permitted')
        test_schema.PostgreSQLMigrationTests.assert_connection()
        cls.sql(file=HERE / '001-up.sql')
        cls.addClassCleanup(cls.sql, file=HERE / '001-down.sql')
        cls.sql(f'''
            SET search_path = yanshi_identity, pg_catalog;
            INSERT INTO principals(id, kind, status, auth_epoch, permission_epoch) VALUES
                ('{PRINCIPAL}', 'user', 'active', 0, 0), ('{OTHER_PRINCIPAL}', 'user', 'active', 0, 0);
            INSERT INTO accounts(id, principal_id, public_handle, status, registered_at, deletion_state)
                VALUES ('{ACCOUNT}', '{PRINCIPAL}', 'synthetic-handle', 'active', '{NOW}', 'none');
            INSERT INTO auth_identities(id, principal_id, provider_key, issuer, app_namespace,
                                        subject_digest, status, normalization_version)
                VALUES ('{IDENTITY}', '{PRINCIPAL}', 'synthetic', 'email', 'test', decode('01', 'hex'), 'pending', 'v1');
            INSERT INTO devices(id, principal_id, device_key, label, platform)
                VALUES ('{DEVICE}', '{PRINCIPAL}', 'synthetic-device', 'Test Device', 'web');
            SET TIME ZONE 'America/New_York';
            INSERT INTO auth_sessions(id, principal_id, device_id, audience, auth_epoch, permission_epoch,
                                      authenticated_at, expires_at, status, last_activity_at, csrf_digest)
                VALUES ('{SESSION}', '{PRINCIPAL}', '{DEVICE}', 'user', 0, 0,
                        '{NOW}', '{ABSOLUTE}', 'active', '{NOW}', decode('02', 'hex'));
            INSERT INTO auth_providers(id, provider_key, protocol, namespace, status)
                VALUES ('{PROVIDER}', 'synthetic', 'email', 'test', 'disabled');
            INSERT INTO auth_provider_versions(id, provider_id, version, config, readiness)
                VALUES ('{PROVIDER_VERSION}', '{PROVIDER}', 1, '{{}}', 'test_ready');
            INSERT INTO verification_challenges(id, purpose, channel_key, target_digest, challenge_digest, status,
                                                attempts, policy_version, issued_at, expires_at, normalization_version)
                VALUES ('{CHALLENGE}', 'registration', 'email', decode('03', 'hex'), decode('04', 'hex'), 'issued',
                        0, 1, '{NOW}', '{CHALLENGE_END}', 'v1');
            INSERT INTO registration_intents(id, challenge_id, verified_identity_digest, policy_version, status, expires_at)
                VALUES ('{INTENT}', '{CHALLENGE}', decode('03', 'hex'), 1, 'pending', '{CHALLENGE_END}');
            INSERT INTO command_receipts(id, actor_id, command_key, idempotency_key, request_hash, result_state)
                VALUES ('{RECEIPT}', '{PRINCIPAL}', 'identity.registration.confirm', 'synthetic', decode('05', 'hex'), 'completed');
            INSERT INTO legal_documents(id, document_key, version, content_ref, content_hash, status)
                VALUES ('{LEGAL}', 'terms', 1, 'synthetic-reference', decode('06', 'hex'), 'draft');
            INSERT INTO legal_acceptances(principal_id, document_id, accepted_at, method, intent_id)
                VALUES ('{PRINCIPAL}', '{LEGAL}', '{NOW}', 'registration', '{INTENT}');
            INSERT INTO auth_registration_policy_guard(current_policy_version, active_legal_set_version, active_legal_ids, registration_open)
                VALUES (1, 1, '[]', false);
        ''')

    @staticmethod
    def transaction(statement):
        return f'BEGIN; SET LOCAL search_path = yanshi_identity, pg_catalog; {statement}; ROLLBACK;'

    def accepts(self, statement):
        self.sql(self.transaction(statement))

    def rejects(self, statement, constraint, sqlstate='23514'):
        self.sql(self.transaction(statement), success=False, sqlstate=sqlstate, constraint=constraint)

    def test_principal_and_identity_rules(self):
        self.rejects("UPDATE principals SET kind='owner'", 'principal_user_kind')
        self.rejects('UPDATE principals SET permission_epoch=-1', 'principal_epochs')
        self.rejects("UPDATE principals SET status='unknown'", 'principal_status')
        self.rejects("UPDATE accounts SET public_handle='person@example.invalid'", 'account_public_handle')
        self.rejects("UPDATE auth_identities SET status='active'", 'active_identity_verified')
        self.rejects(f"UPDATE auth_identities SET principal_id='{OTHER_PRINCIPAL}'", 'identity_binding_immutable')
        self.accepts(f"UPDATE auth_identities SET status='active', verified_at='{NOW}'")

    def test_password_requires_a_bound_phc_digest(self):
        phc = '$argon2id$v=19$m=65536,t=3,p=1$c29tZXNhbHQ$Ynl0ZXNmb3JmaXh0dXJl'
        digest = f"decode('{phc.encode('ascii').hex()}', 'hex')"

        def insert(identity=f"'{IDENTITY}'", secret=digest, secret_ref='NULL', public_key='NULL'):
            return f'''
                INSERT INTO auth_credentials(principal_id, identity_id, kind, secret_digest, status,
                                             metadata, secret_ref, public_key)
                    VALUES ('{PRINCIPAL}', {identity}, 'password', {secret}, 'active', '{{}}', {secret_ref}, {public_key})
            '''

        self.accepts(insert())
        for statement in (insert(identity='NULL'), insert(secret='NULL'), insert(secret="decode('00ff', 'hex')"),
                          insert(secret_ref="'synthetic-reference'"), insert(public_key="decode('01', 'hex')")):
            self.rejects(statement, 'password_credential_shape')

    def test_session_activity_and_absolute_expiry(self):
        self.accepts(f"UPDATE auth_sessions SET last_activity_at='{ABSOLUTE}'")
        self.accepts(f"UPDATE auth_sessions SET revoked_at='{NOW}', csrf_digest=NULL")
        self.rejects(f"UPDATE auth_sessions SET revoked_at='{NOW}'", 'session_csrf_active_only')
        self.rejects("UPDATE auth_sessions SET audience='owner'", 'session_audience_mfa')
        self.rejects("UPDATE auth_sessions SET last_activity_at='infinity'", 'session_activity_bounds')
        self.rejects('UPDATE auth_sessions SET last_activity_at=last_activity_at - INTERVAL \'1 second\'',
                     'session_activity_monotonic')
        self.rejects('UPDATE auth_sessions SET authenticated_at=authenticated_at + INTERVAL \'1 second\', '
                     'expires_at=expires_at + INTERVAL \'1 second\', last_activity_at=last_activity_at + INTERVAL \'1 second\'',
                     'session_absolute_window_immutable')
        self.rejects(f'''
            INSERT INTO auth_sessions(principal_id, device_id, audience, auth_epoch, permission_epoch,
                                      authenticated_at, expires_at, status, last_activity_at)
                VALUES ('{PRINCIPAL}', '{DEVICE}', 'user', 0, 0, '{NOW}', '{CHALLENGE_END}', 'active', '{NOW}')
        ''', 'session_absolute_expiry')

    def test_credential_expiry_bounds(self):
        access = f'''
            INSERT INTO access_credentials(principal_id, session_id, token_digest, issued_at, expires_at,
                                           auth_epoch, permission_epoch, audience)
                VALUES ('{PRINCIPAL}', '{SESSION}', decode('01', 'hex'), '{NOW}',
                        TIMESTAMPTZ '{NOW}' + INTERVAL '{{seconds}} seconds', 0, 0, 'user')
        '''
        self.accepts(access.format(seconds=600))
        self.rejects(access.format(seconds=601), 'access_expiry_bound')
        self.rejects(access.format(seconds=0), 'access_expiry_bound')
        self.rejects(f'''
            INSERT INTO refresh_credentials(principal_id, session_id, family_id, token_digest, issued_at, expires_at)
                VALUES ('{PRINCIPAL}', '{SESSION}', gen_random_uuid(), decode('01', 'hex'), '{NOW}', 'infinity')
        ''', 'refresh_expiry_order')

    def test_registration_challenge_and_intent_rules(self):
        self.accepts("UPDATE verification_challenges SET attempts=5, status='locked'")
        self.rejects('UPDATE verification_challenges SET attempts=5', 'challenge_locked_at_limit')
        self.rejects("UPDATE verification_challenges SET attempts=6, status='locked'", 'challenge_attempt_limit')
        self.rejects("UPDATE verification_challenges SET purpose='login'", 'challenge_registration_only')
        self.rejects("UPDATE verification_challenges SET issued_at='infinity', expires_at='infinity'", 'challenge_expiry')
        self.accepts(f'''
            UPDATE registration_intents SET status='created', account_id='{ACCOUNT}', confirmed_at='{NOW}',
                                            confirmation_receipt_id='{RECEIPT}'
        ''')
        self.rejects(f"UPDATE registration_intents SET account_id='{ACCOUNT}'", 'intent_account_creation_facts')
        self.rejects(f"UPDATE registration_intents SET status='created', account_id='{ACCOUNT}', confirmed_at='{NOW}'",
                     'intent_account_creation_facts')

    def test_registration_ticket_and_guard_rules(self):
        ticket = f'''
            INSERT INTO purpose_tickets(ticket_digest, purpose, challenge_id, intent_id, verified_identity_digest,
                                        audience, issued_at, expires_at, policy_version, binding_hash)
                VALUES (decode('01', 'hex'), '{{purpose}}', '{CHALLENGE}', {{intent}}, decode('03', 'hex'),
                        'user', '{NOW}', TIMESTAMPTZ '{NOW}' + INTERVAL '{{seconds}} seconds', 1, decode('01', 'hex'))
        '''
        self.accepts(ticket.format(purpose='registration_verify', intent='NULL', seconds=300))
        self.accepts(ticket.format(purpose='registration_confirm', intent=f"'{INTENT}'", seconds=300))
        self.rejects(ticket.format(purpose='registration_verify', intent='NULL', seconds=301), 'ticket_expiry_bound')
        self.rejects(ticket.format(purpose='registration_confirm', intent='NULL', seconds=300), 'ticket_registration_purpose')
        self.rejects(ticket.format(purpose='registration_verify', intent=f"'{INTENT}'", seconds=300), 'ticket_registration_purpose')
        self.rejects(f'''
            INSERT INTO auth_target_guards(target_digest, purpose, active_challenge_id, normalization_version)
                VALUES (decode('03', 'hex'), '__all__', '{CHALLENGE}', 'v1')
        ''', 'target_global_has_no_challenge')
        self.rejects('''
            INSERT INTO auth_registration_policy_guard(current_policy_version, active_legal_set_version, active_legal_ids, registration_open)
                VALUES (1, 1, '[]', false)
        ''', 'registration_policy_singleton', '23505')
        self.rejects('UPDATE auth_registration_policy_guard SET id=gen_random_uuid()', 'registration_policy_id_immutable')
        self.rejects('DELETE FROM auth_registration_policy_guard', 'registration_policy_no_delete')
        self.accepts('UPDATE auth_registration_policy_guard SET registration_open=true, revision=1')

    def test_version_and_acceptance_immutability(self):
        self.rejects("UPDATE auth_provider_versions SET readiness='ready'", 'provider_version_immutable')
        self.rejects('DELETE FROM auth_provider_versions', 'provider_version_immutable')
        self.accepts('UPDATE auth_providers SET active_version=1')
        self.rejects("UPDATE legal_documents SET content_ref='replacement'", 'legal_document_content_immutable')
        self.accepts(f"UPDATE legal_documents SET status='published', published_at='{NOW}'")
        self.rejects("UPDATE legal_acceptances SET method='replacement'", 'legal_acceptance_immutable')
        self.rejects('DELETE FROM legal_acceptances', 'legal_acceptance_immutable')
        self.rejects('DELETE FROM auth_identities', 'identity_binding_no_delete')
        self.rejects(f"""
            INSERT INTO legal_documents(document_key, version, content_ref, content_hash, status)
            VALUES ('unreferenced', 1, 'test-document', decode('07','hex'), 'draft');
            DELETE FROM legal_documents WHERE document_key='unreferenced'
        """, 'legal_document_no_delete')
