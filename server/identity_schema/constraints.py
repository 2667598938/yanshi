"""Database-enforceable rules for the isolated R1-01A schema."""


# Sourced from the field contract; the durations and attempt limit are supplied
# by the R1-01A approved parameters. Match PHC structure without fixing the KDF
# cost or decoding arbitrary bytea as text.
ARGON2ID_PHC = (
    r'^\$argon2id\$v=[0-9]+\$m=[1-9][0-9]*,t=[1-9][0-9]*,p=[1-9][0-9]*'
    r'\$[A-Za-z0-9+/]+\$[A-Za-z0-9+/]+$'
)


def checks(parameters):
    absolute = parameters['session']['absolute_ttl_s']
    access = parameters['session']['access_ttl_s']
    challenge = parameters['otp']['ttl_s']
    attempts = parameters['otp']['max_wrong_per_challenge']
    verify = parameters['ticket_max_ttl_s']['verification']
    confirm = parameters['ticket_max_ttl_s']['registration_intent']
    return {
        'principals': {
            'principal_user_kind': "kind = 'user'",
            'principal_status': "status IN ('active', 'disabled')",
            'principal_epochs': 'auth_epoch >= 0 AND permission_epoch >= 0',
        },
        'accounts': {
            'account_active': "status = 'active'",
            'account_public_handle': "position('@' in public_handle) = 0",
        },
        'auth_identities': {
            'active_identity_verified': "status <> 'active' OR verified_at IS NOT NULL",
        },
        'auth_credentials': {
            'password_credential_shape': (
                "kind <> 'password' OR (identity_id IS NOT NULL AND secret_digest IS NOT NULL "
                "AND public_key IS NULL AND secret_ref IS NULL "
                f"AND encode(secret_digest, 'escape') ~ $phc${ARGON2ID_PHC}$phc$)"
            ),
        },
        'auth_sessions': {
            'session_audience_mfa': "audience = 'user' AND mfa_at IS NULL",
            'session_epochs': 'auth_epoch >= 0 AND permission_epoch >= 0',
            'session_absolute_expiry': (
                'isfinite(authenticated_at) '
                f"AND expires_at = authenticated_at + INTERVAL '{absolute} seconds'"
            ),
            'session_activity_bounds': 'last_activity_at BETWEEN authenticated_at AND expires_at',
            'session_csrf_active_only': "csrf_digest IS NULL OR (status = 'active' AND revoked_at IS NULL)",
        },
        'refresh_credentials': {
            'refresh_expiry_order': 'isfinite(issued_at) AND isfinite(expires_at) AND expires_at > issued_at',
            'refresh_parent_distinct': 'parent_id IS NULL OR parent_id <> id',
        },
        'access_credentials': {
            'access_user_audience': "audience = 'user'",
            'access_epochs': 'auth_epoch >= 0 AND permission_epoch >= 0',
            'access_expiry_bound': (
                'isfinite(issued_at) AND expires_at > issued_at '
                f"AND expires_at <= issued_at + INTERVAL '{access} seconds'"
            ),
        },
        'verification_challenges': {
            # ten-operation-contracts.candidate.json maps channel='email' to channel_key.
            'challenge_registration_only': "principal_id IS NULL AND purpose = 'registration' AND channel_key = 'email'",
            'challenge_expiry': (
                f"isfinite(issued_at) AND expires_at = issued_at + INTERVAL '{challenge} seconds'"
            ),
            'challenge_attempt_limit': f'attempts BETWEEN 0 AND {attempts}',
            'challenge_locked_at_limit': f"attempts < {attempts} OR status = 'locked'",
        },
        'registration_intents': {
            'intent_account_creation_facts': (
                "(status = 'created' AND account_id IS NOT NULL AND confirmed_at IS NOT NULL "
                'AND confirmation_receipt_id IS NOT NULL) OR '
                "(status <> 'created' AND account_id IS NULL AND confirmed_at IS NULL "
                'AND confirmation_receipt_id IS NULL)'
            ),
        },
        'purpose_tickets': {
            'ticket_registration_purpose': (
                "(purpose = 'registration_verify' AND intent_id IS NULL) OR "
                "(purpose = 'registration_confirm' AND intent_id IS NOT NULL)"
            ),
            # The challenge's deadline is a cross-row check in the issuing command.
            'ticket_expiry_bound': (
                'isfinite(issued_at) AND expires_at > issued_at AND expires_at <= issued_at + CASE '
                f"WHEN purpose = 'registration_verify' THEN INTERVAL '{verify} seconds' "
                f"WHEN purpose = 'registration_confirm' THEN INTERVAL '{confirm} seconds' END"
            ),
        },
        'auth_target_guards': {
            'target_global_has_no_challenge': "purpose <> '__all__' OR active_challenge_id IS NULL",
        },
        'auth_rate_attempts': {
            'rate_attempt_business_purpose': "purpose <> '__all__'",
        },
        'preauth_issue_receipts': {
            'preauth_receipt_business_purpose': "purpose <> '__all__'",
        },
        'command_receipts': {
            'receipt_nonnegative_revision': 'new_revision IS NULL OR new_revision >= 0',
        },
        'domain_outbox': {
            'outbox_identity_event': "event_type IN ('AccountCreated', 'SessionRevoked')",
            'outbox_nonnegative_revision': 'aggregate_revision >= 0',
        },
    }


def guard_statements(schema):
    """Install constraints requiring the old row or uniqueness across rows."""
    statements = [
        # The deployment fixture supplies the ID. The index also protects
        # competing inserts that use different IDs.
        f'CREATE UNIQUE INDEX registration_policy_singleton ON {schema}.auth_registration_policy_guard ((true));',
        f'''CREATE FUNCTION {schema}.reject_guarded_change() RETURNS trigger
LANGUAGE plpgsql
AS $guard$
BEGIN
  RAISE check_violation USING MESSAGE = TG_ARGV[0],
    SCHEMA = TG_TABLE_SCHEMA, TABLE = TG_TABLE_NAME, CONSTRAINT = TG_NAME;
END;
$guard$;''',
    ]

    def guard(table, name, events, message, when=None):
        statement = f'CREATE TRIGGER {name} BEFORE {events} ON {schema}.{table}\nFOR EACH ROW'
        if when:
            statement += f' WHEN ({when})'
        statements.append(f"{statement}\nEXECUTE FUNCTION {schema}.reject_guarded_change('{message}');")

    def immutable_fields(table, name, fields, message):
        old = ', '.join(f'OLD.{field}' for field in fields)
        new = ', '.join(f'NEW.{field}' for field in fields)
        guard(table, name, 'UPDATE', message, f'ROW({old}) IS DISTINCT FROM ROW({new})')

    immutable_fields('auth_identities', 'identity_binding_immutable',
                     ('principal_id', 'issuer', 'app_namespace', 'subject_digest', 'normalization_version'),
                     'Identity bindings and normalization version are immutable')
    guard('auth_identities', 'identity_binding_no_delete', 'DELETE',
          'Historical identity bindings cannot be removed and reassigned')
    immutable_fields('auth_sessions', 'session_absolute_window_immutable', ('authenticated_at', 'expires_at'),
                     'The absolute session window is immutable')
    guard('auth_sessions', 'session_activity_monotonic', 'UPDATE', 'Session activity cannot move backwards',
          'NEW.last_activity_at < OLD.last_activity_at')
    guard('auth_provider_versions', 'provider_version_immutable', 'UPDATE OR DELETE',
          'Provider versions are immutable')
    immutable_fields('legal_documents', 'legal_document_content_immutable',
                     ('id', 'document_key', 'version', 'content_ref', 'content_hash'),
                     'Legal document version content is immutable')
    guard('legal_documents', 'legal_document_no_delete', 'DELETE',
          'Legal document versions cannot be removed and reused')
    guard('legal_acceptances', 'legal_acceptance_immutable', 'UPDATE OR DELETE',
          'Legal acceptances are immutable')
    immutable_fields('auth_registration_policy_guard', 'registration_policy_id_immutable', ('id',),
                     'The registration policy guard ID is immutable')
    guard('auth_registration_policy_guard', 'registration_policy_no_delete', 'DELETE',
          'The registration policy guard must remain available after initialization')
    return statements
