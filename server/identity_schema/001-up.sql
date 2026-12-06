BEGIN;

SET LOCAL lock_timeout = '5s';

CREATE SCHEMA yanshi_identity;

CREATE TABLE yanshi_identity."principals" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "kind" TEXT NOT NULL,
  "status" TEXT NOT NULL,
  "auth_epoch" BIGINT NOT NULL,
  "permission_epoch" BIGINT NOT NULL,
  "disabled_at" TIMESTAMPTZ,
  PRIMARY KEY ("id"),
  CONSTRAINT "principal_user_kind" CHECK (kind = 'user'),
  CONSTRAINT "principal_status" CHECK (status IN ('active', 'disabled')),
  CONSTRAINT "principal_epochs" CHECK (auth_epoch >= 0 AND permission_epoch >= 0)
);

CREATE INDEX "principals_idx_0" ON yanshi_identity."principals" ("kind", "status");

CREATE TABLE yanshi_identity."accounts" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "principal_id" UUID NOT NULL,
  "public_handle" TEXT NOT NULL,
  "status" TEXT NOT NULL,
  "registered_at" TIMESTAMPTZ NOT NULL,
  "deletion_state" TEXT NOT NULL,
  PRIMARY KEY ("id"),
  UNIQUE ("principal_id"),
  UNIQUE ("public_handle"),
  CONSTRAINT "account_active" CHECK (status = 'active'),
  CONSTRAINT "account_public_handle" CHECK (position('@' in public_handle) = 0)
);

CREATE INDEX "accounts_idx_0" ON yanshi_identity."accounts" ("status", "registered_at");

CREATE TABLE yanshi_identity."auth_identities" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "principal_id" UUID NOT NULL,
  "provider_key" TEXT NOT NULL,
  "issuer" TEXT NOT NULL,
  "app_namespace" TEXT NOT NULL,
  "subject_digest" BYTEA NOT NULL,
  "subject_cipher" BYTEA,
  "status" TEXT NOT NULL,
  "verified_at" TIMESTAMPTZ,
  "unlinked_at" TIMESTAMPTZ,
  "normalization_version" TEXT NOT NULL,
  PRIMARY KEY ("id"),
  UNIQUE ("principal_id", "id"),
  UNIQUE ("issuer", "app_namespace", "subject_digest"),
  CONSTRAINT "active_identity_verified" CHECK (status <> 'active' OR verified_at IS NOT NULL)
);

CREATE INDEX "auth_identities_idx_0" ON yanshi_identity."auth_identities" ("principal_id", "status");

CREATE INDEX "auth_identities_idx_1" ON yanshi_identity."auth_identities" ("principal_id", "provider_key");

CREATE TABLE yanshi_identity."auth_credentials" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "principal_id" UUID NOT NULL,
  "identity_id" UUID,
  "kind" TEXT NOT NULL,
  "secret_digest" BYTEA,
  "public_key" BYTEA,
  "secret_ref" TEXT,
  "status" TEXT NOT NULL,
  "last_used_at" TIMESTAMPTZ,
  "revoked_at" TIMESTAMPTZ,
  "metadata" JSONB NOT NULL,
  PRIMARY KEY ("id"),
  UNIQUE ("principal_id", "id"),
  CONSTRAINT "password_credential_shape" CHECK (kind <> 'password' OR (identity_id IS NOT NULL AND secret_digest IS NOT NULL AND public_key IS NULL AND secret_ref IS NULL AND encode(secret_digest, 'escape') ~ $phc$^\$argon2id\$v=[0-9]+\$m=[1-9][0-9]*,t=[1-9][0-9]*,p=[1-9][0-9]*\$[A-Za-z0-9+/]+\$[A-Za-z0-9+/]+$$phc$))
);

CREATE INDEX "auth_credentials_idx_0" ON yanshi_identity."auth_credentials" ("principal_id", "kind", "status");

CREATE TABLE yanshi_identity."devices" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "principal_id" UUID NOT NULL,
  "device_key" TEXT NOT NULL,
  "label" TEXT NOT NULL,
  "platform" TEXT NOT NULL,
  "last_seen_at" TIMESTAMPTZ,
  "revoked_at" TIMESTAMPTZ,
  PRIMARY KEY ("id"),
  UNIQUE ("principal_id", "id"),
  UNIQUE ("principal_id", "device_key")
);

CREATE INDEX "devices_idx_0" ON yanshi_identity."devices" ("principal_id", "last_seen_at");

CREATE TABLE yanshi_identity."auth_sessions" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "principal_id" UUID NOT NULL,
  "device_id" UUID NOT NULL,
  "audience" TEXT NOT NULL,
  "identity_id" UUID,
  "auth_epoch" BIGINT NOT NULL,
  "permission_epoch" BIGINT NOT NULL,
  "authenticated_at" TIMESTAMPTZ NOT NULL,
  "expires_at" TIMESTAMPTZ NOT NULL,
  "revoked_at" TIMESTAMPTZ,
  "mfa_at" TIMESTAMPTZ,
  "status" TEXT NOT NULL,
  "last_activity_at" TIMESTAMPTZ NOT NULL,
  "csrf_digest" BYTEA,
  PRIMARY KEY ("id"),
  UNIQUE ("principal_id", "id"),
  CONSTRAINT "session_audience_mfa" CHECK (audience = 'user' AND mfa_at IS NULL),
  CONSTRAINT "session_epochs" CHECK (auth_epoch >= 0 AND permission_epoch >= 0),
  CONSTRAINT "session_absolute_expiry" CHECK (isfinite(authenticated_at) AND expires_at = authenticated_at + INTERVAL '2592000 seconds'),
  CONSTRAINT "session_activity_bounds" CHECK (last_activity_at BETWEEN authenticated_at AND expires_at),
  CONSTRAINT "session_csrf_active_only" CHECK (csrf_digest IS NULL OR (status = 'active' AND revoked_at IS NULL))
);

CREATE INDEX "auth_sessions_idx_0" ON yanshi_identity."auth_sessions" ("principal_id", "status", "expires_at");

CREATE INDEX "auth_sessions_idx_1" ON yanshi_identity."auth_sessions" ("device_id", "status");

CREATE TABLE yanshi_identity."refresh_credentials" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "principal_id" UUID NOT NULL,
  "session_id" UUID NOT NULL,
  "family_id" UUID NOT NULL,
  "token_digest" BYTEA NOT NULL,
  "parent_id" UUID,
  "issued_at" TIMESTAMPTZ NOT NULL,
  "expires_at" TIMESTAMPTZ NOT NULL,
  "consumed_at" TIMESTAMPTZ,
  "revoked_at" TIMESTAMPTZ,
  PRIMARY KEY ("id"),
  UNIQUE ("principal_id", "id"),
  UNIQUE ("principal_id", "session_id", "family_id", "id"),
  UNIQUE ("token_digest"),
  UNIQUE ("parent_id"),
  CONSTRAINT "refresh_expiry_order" CHECK (isfinite(issued_at) AND isfinite(expires_at) AND expires_at > issued_at),
  CONSTRAINT "refresh_parent_distinct" CHECK (parent_id IS NULL OR parent_id <> id)
);

CREATE INDEX "refresh_credentials_idx_0" ON yanshi_identity."refresh_credentials" ("family_id", "issued_at");

CREATE INDEX "refresh_credentials_idx_1" ON yanshi_identity."refresh_credentials" ("session_id", "expires_at");

CREATE TABLE yanshi_identity."access_credentials" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "principal_id" UUID NOT NULL,
  "session_id" UUID NOT NULL,
  "token_digest" BYTEA NOT NULL,
  "issued_at" TIMESTAMPTZ NOT NULL,
  "expires_at" TIMESTAMPTZ NOT NULL,
  "auth_epoch" BIGINT NOT NULL,
  "permission_epoch" BIGINT NOT NULL,
  "audience" TEXT NOT NULL,
  "revoked_at" TIMESTAMPTZ,
  PRIMARY KEY ("id"),
  UNIQUE ("token_digest"),
  CONSTRAINT "access_user_audience" CHECK (audience = 'user'),
  CONSTRAINT "access_epochs" CHECK (auth_epoch >= 0 AND permission_epoch >= 0),
  CONSTRAINT "access_expiry_bound" CHECK (isfinite(issued_at) AND expires_at > issued_at AND expires_at <= issued_at + INTERVAL '600 seconds')
);

CREATE INDEX "access_credentials_idx_0" ON yanshi_identity."access_credentials" ("session_id", "expires_at");

CREATE INDEX "access_credentials_idx_1" ON yanshi_identity."access_credentials" ("expires_at");

CREATE TABLE yanshi_identity."auth_providers" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "provider_key" TEXT NOT NULL,
  "protocol" TEXT NOT NULL,
  "namespace" TEXT NOT NULL,
  "status" TEXT NOT NULL,
  "active_version" BIGINT,
  PRIMARY KEY ("id"),
  UNIQUE ("provider_key", "namespace")
);

CREATE INDEX "auth_providers_idx_0" ON yanshi_identity."auth_providers" ("status");

CREATE TABLE yanshi_identity."auth_provider_versions" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "provider_id" UUID NOT NULL,
  "version" BIGINT NOT NULL,
  "config" JSONB NOT NULL,
  "secret_ref" TEXT,
  "readiness" TEXT NOT NULL,
  "verified_at" TIMESTAMPTZ,
  PRIMARY KEY ("id"),
  UNIQUE ("provider_id", "version")
);

CREATE INDEX "auth_provider_versions_idx_0" ON yanshi_identity."auth_provider_versions" ("provider_id", "readiness");

CREATE TABLE yanshi_identity."verification_challenges" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "principal_id" UUID,
  "purpose" TEXT NOT NULL,
  "channel_key" TEXT NOT NULL,
  "target_digest" BYTEA NOT NULL,
  "challenge_digest" BYTEA NOT NULL,
  "status" TEXT NOT NULL,
  "attempts" INTEGER NOT NULL,
  "policy_version" BIGINT NOT NULL,
  "issued_at" TIMESTAMPTZ NOT NULL,
  "expires_at" TIMESTAMPTZ NOT NULL,
  "verified_at" TIMESTAMPTZ,
  "consumed_at" TIMESTAMPTZ,
  "normalized_target_cipher" BYTEA,
  "normalization_version" TEXT NOT NULL,
  PRIMARY KEY ("id"),
  CONSTRAINT "challenge_registration_only" CHECK (principal_id IS NULL AND purpose = 'registration' AND channel_key = 'email'),
  CONSTRAINT "challenge_expiry" CHECK (isfinite(issued_at) AND expires_at = issued_at + INTERVAL '300 seconds'),
  CONSTRAINT "challenge_attempt_limit" CHECK (attempts BETWEEN 0 AND 5),
  CONSTRAINT "challenge_locked_at_limit" CHECK (attempts < 5 OR status = 'locked')
);

CREATE INDEX "verification_challenges_idx_0" ON yanshi_identity."verification_challenges" ("target_digest", "purpose", "issued_at");

CREATE INDEX "verification_challenges_idx_1" ON yanshi_identity."verification_challenges" ("status", "expires_at");

CREATE TABLE yanshi_identity."verification_deliveries" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "challenge_id" UUID NOT NULL,
  "provider_version_id" UUID NOT NULL,
  "attempt_no" INTEGER NOT NULL,
  "external_id" TEXT,
  "status" TEXT NOT NULL,
  "requested_at" TIMESTAMPTZ NOT NULL,
  "delivered_at" TIMESTAMPTZ,
  "cost_minor" BIGINT,
  "currency" TEXT,
  PRIMARY KEY ("id"),
  UNIQUE ("challenge_id", "attempt_no")
);

CREATE INDEX "verification_deliveries_idx_0" ON yanshi_identity."verification_deliveries" ("status", "requested_at");

CREATE TABLE yanshi_identity."registration_intents" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "challenge_id" UUID NOT NULL,
  "verified_identity_digest" BYTEA NOT NULL,
  "policy_version" BIGINT NOT NULL,
  "status" TEXT NOT NULL,
  "expires_at" TIMESTAMPTZ NOT NULL,
  "confirmed_at" TIMESTAMPTZ,
  "account_id" UUID,
  "confirm_key" TEXT,
  "confirm_hash" BYTEA,
  "confirmation_receipt_id" UUID,
  PRIMARY KEY ("id"),
  UNIQUE ("challenge_id"),
  CONSTRAINT "intent_account_creation_facts" CHECK ((status = 'created' AND account_id IS NOT NULL AND confirmed_at IS NOT NULL AND confirmation_receipt_id IS NOT NULL) OR (status <> 'created' AND account_id IS NULL AND confirmed_at IS NULL AND confirmation_receipt_id IS NULL))
);

CREATE INDEX "registration_intents_idx_0" ON yanshi_identity."registration_intents" ("status", "expires_at");

CREATE INDEX "registration_intents_idx_1" ON yanshi_identity."registration_intents" ("verified_identity_digest");

CREATE TABLE yanshi_identity."purpose_tickets" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "ticket_digest" BYTEA NOT NULL,
  "purpose" TEXT NOT NULL,
  "challenge_id" UUID NOT NULL,
  "intent_id" UUID,
  "verified_identity_digest" BYTEA NOT NULL,
  "principal_id" UUID,
  "audience" TEXT NOT NULL,
  "issued_at" TIMESTAMPTZ NOT NULL,
  "expires_at" TIMESTAMPTZ NOT NULL,
  "consumed_at" TIMESTAMPTZ,
  "revoked_at" TIMESTAMPTZ,
  "policy_version" BIGINT NOT NULL,
  "binding_hash" BYTEA NOT NULL,
  PRIMARY KEY ("id"),
  UNIQUE ("ticket_digest"),
  UNIQUE ("challenge_id", "purpose"),
  CONSTRAINT "ticket_registration_purpose" CHECK ((purpose = 'registration_verify' AND intent_id IS NULL) OR (purpose = 'registration_confirm' AND intent_id IS NOT NULL)),
  CONSTRAINT "ticket_expiry_bound" CHECK (isfinite(issued_at) AND expires_at > issued_at AND expires_at <= issued_at + CASE WHEN purpose = 'registration_verify' THEN INTERVAL '300 seconds' WHEN purpose = 'registration_confirm' THEN INTERVAL '600 seconds' END)
);

CREATE INDEX "purpose_tickets_idx_0" ON yanshi_identity."purpose_tickets" ("challenge_id", "purpose");

CREATE INDEX "purpose_tickets_idx_1" ON yanshi_identity."purpose_tickets" ("expires_at");

CREATE TABLE yanshi_identity."auth_target_guards" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "target_digest" BYTEA NOT NULL,
  "purpose" TEXT NOT NULL,
  "active_challenge_id" UUID,
  "normalization_version" TEXT NOT NULL,
  PRIMARY KEY ("id"),
  UNIQUE ("target_digest", "purpose"),
  CONSTRAINT "target_global_has_no_challenge" CHECK (purpose <> '__all__' OR active_challenge_id IS NULL)
);

CREATE TABLE yanshi_identity."auth_rate_attempts" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "target_digest" BYTEA NOT NULL,
  "purpose" TEXT NOT NULL,
  "challenge_id" UUID,
  "kind" TEXT NOT NULL,
  "occurred_at" TIMESTAMPTZ NOT NULL,
  "request_fingerprint" BYTEA,
  PRIMARY KEY ("id"),
  CONSTRAINT "rate_attempt_business_purpose" CHECK (purpose <> '__all__')
);

CREATE INDEX "auth_rate_attempts_idx_0" ON yanshi_identity."auth_rate_attempts" ("target_digest", "kind", "occurred_at");

CREATE INDEX "auth_rate_attempts_idx_1" ON yanshi_identity."auth_rate_attempts" ("target_digest", "purpose", "kind", "occurred_at");

CREATE TABLE yanshi_identity."auth_registration_policy_guard" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "current_policy_version" BIGINT NOT NULL,
  "active_legal_set_version" BIGINT NOT NULL,
  "active_legal_ids" JSONB NOT NULL,
  "registration_open" BOOLEAN NOT NULL,
  PRIMARY KEY ("id")
);

CREATE TABLE yanshi_identity."preauth_issue_receipts" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "target_digest" BYTEA NOT NULL,
  "purpose" TEXT NOT NULL,
  "idempotency_key" TEXT NOT NULL,
  "request_hash" BYTEA NOT NULL,
  "challenge_id" UUID NOT NULL,
  "expires_at" TIMESTAMPTZ NOT NULL,
  PRIMARY KEY ("id"),
  UNIQUE ("target_digest", "purpose", "idempotency_key"),
  CONSTRAINT "preauth_receipt_business_purpose" CHECK (purpose <> '__all__')
);

CREATE INDEX "preauth_issue_receipts_idx_0" ON yanshi_identity."preauth_issue_receipts" ("expires_at");

CREATE TABLE yanshi_identity."legal_documents" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "document_key" TEXT NOT NULL,
  "version" BIGINT NOT NULL,
  "content_ref" TEXT NOT NULL,
  "content_hash" BYTEA NOT NULL,
  "published_at" TIMESTAMPTZ,
  "status" TEXT NOT NULL,
  PRIMARY KEY ("id"),
  UNIQUE ("document_key", "version")
);

CREATE INDEX "legal_documents_idx_0" ON yanshi_identity."legal_documents" ("document_key", "status");

CREATE TABLE yanshi_identity."legal_acceptances" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "principal_id" UUID NOT NULL,
  "document_id" UUID NOT NULL,
  "accepted_at" TIMESTAMPTZ NOT NULL,
  "method" TEXT NOT NULL,
  "intent_id" UUID,
  PRIMARY KEY ("id"),
  UNIQUE ("principal_id", "id"),
  UNIQUE ("principal_id", "document_id")
);

CREATE INDEX "legal_acceptances_idx_0" ON yanshi_identity."legal_acceptances" ("principal_id", "accepted_at");

CREATE TABLE yanshi_identity."command_receipts" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "actor_id" UUID NOT NULL,
  "command_key" TEXT NOT NULL,
  "idempotency_key" TEXT NOT NULL,
  "request_hash" BYTEA NOT NULL,
  "result_state" TEXT NOT NULL,
  "aggregate_ref" UUID,
  "new_revision" BIGINT,
  "receipt_payload" JSONB,
  "completed_at" TIMESTAMPTZ,
  PRIMARY KEY ("id"),
  UNIQUE ("actor_id", "command_key", "idempotency_key"),
  CONSTRAINT "receipt_nonnegative_revision" CHECK (new_revision IS NULL OR new_revision >= 0)
);

CREATE INDEX "command_receipts_idx_0" ON yanshi_identity."command_receipts" ("actor_id", "created_at");

CREATE TABLE yanshi_identity."domain_outbox" (
  "id" UUID NOT NULL DEFAULT gen_random_uuid(),
  "created_at" TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "revision" BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
  "event_id" UUID NOT NULL,
  "producer_domain" TEXT NOT NULL,
  "event_type" TEXT NOT NULL,
  "schema_version" INTEGER NOT NULL,
  "aggregate_kind" TEXT NOT NULL,
  "aggregate_id" UUID NOT NULL,
  "aggregate_revision" BIGINT NOT NULL,
  "owner_scope_ref" UUID,
  "correlation_id" UUID,
  "causation_id" UUID,
  "receipt_id" UUID,
  "payload" JSONB NOT NULL,
  "occurred_at" TIMESTAMPTZ NOT NULL,
  "effective_at" TIMESTAMPTZ,
  "publish_state" TEXT NOT NULL,
  "published_at" TIMESTAMPTZ,
  PRIMARY KEY ("id"),
  UNIQUE ("event_id"),
  CONSTRAINT "outbox_identity_event" CHECK (event_type IN ('AccountCreated', 'SessionRevoked')),
  CONSTRAINT "outbox_nonnegative_revision" CHECK (aggregate_revision >= 0)
);

CREATE INDEX "domain_outbox_idx_0" ON yanshi_identity."domain_outbox" ("publish_state", "created_at");

CREATE INDEX "domain_outbox_idx_1" ON yanshi_identity."domain_outbox" ("producer_domain", "aggregate_id", "aggregate_revision");

ALTER TABLE yanshi_identity."accounts" ADD CONSTRAINT "accounts_fk_0" FOREIGN KEY ("principal_id") REFERENCES yanshi_identity."principals" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."auth_identities" ADD CONSTRAINT "auth_identities_fk_0" FOREIGN KEY ("principal_id") REFERENCES yanshi_identity."principals" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."auth_credentials" ADD CONSTRAINT "auth_credentials_fk_0" FOREIGN KEY ("principal_id") REFERENCES yanshi_identity."principals" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."auth_credentials" ADD CONSTRAINT "auth_credentials_fk_1" FOREIGN KEY ("principal_id", "identity_id") REFERENCES yanshi_identity."auth_identities" ("principal_id", "id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."devices" ADD CONSTRAINT "devices_fk_0" FOREIGN KEY ("principal_id") REFERENCES yanshi_identity."principals" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."auth_sessions" ADD CONSTRAINT "auth_sessions_fk_0" FOREIGN KEY ("principal_id") REFERENCES yanshi_identity."principals" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."auth_sessions" ADD CONSTRAINT "auth_sessions_fk_1" FOREIGN KEY ("principal_id", "device_id") REFERENCES yanshi_identity."devices" ("principal_id", "id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."auth_sessions" ADD CONSTRAINT "auth_sessions_fk_2" FOREIGN KEY ("principal_id", "identity_id") REFERENCES yanshi_identity."auth_identities" ("principal_id", "id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."refresh_credentials" ADD CONSTRAINT "refresh_credentials_fk_0" FOREIGN KEY ("principal_id", "session_id") REFERENCES yanshi_identity."auth_sessions" ("principal_id", "id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."refresh_credentials" ADD CONSTRAINT "refresh_credentials_fk_1" FOREIGN KEY ("principal_id", "session_id", "family_id", "parent_id") REFERENCES yanshi_identity."refresh_credentials" ("principal_id", "session_id", "family_id", "id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."access_credentials" ADD CONSTRAINT "access_credentials_fk_0" FOREIGN KEY ("principal_id", "session_id") REFERENCES yanshi_identity."auth_sessions" ("principal_id", "id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."auth_providers" ADD CONSTRAINT "auth_providers_fk_0" FOREIGN KEY ("id", "active_version") REFERENCES yanshi_identity."auth_provider_versions" ("provider_id", "version") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."auth_provider_versions" ADD CONSTRAINT "auth_provider_versions_fk_0" FOREIGN KEY ("provider_id") REFERENCES yanshi_identity."auth_providers" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."verification_challenges" ADD CONSTRAINT "verification_challenges_fk_0" FOREIGN KEY ("principal_id") REFERENCES yanshi_identity."principals" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."verification_deliveries" ADD CONSTRAINT "verification_deliveries_fk_0" FOREIGN KEY ("challenge_id") REFERENCES yanshi_identity."verification_challenges" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."verification_deliveries" ADD CONSTRAINT "verification_deliveries_fk_1" FOREIGN KEY ("provider_version_id") REFERENCES yanshi_identity."auth_provider_versions" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."registration_intents" ADD CONSTRAINT "registration_intents_fk_0" FOREIGN KEY ("challenge_id") REFERENCES yanshi_identity."verification_challenges" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."registration_intents" ADD CONSTRAINT "registration_intents_fk_1" FOREIGN KEY ("account_id") REFERENCES yanshi_identity."accounts" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."registration_intents" ADD CONSTRAINT "registration_intents_fk_2" FOREIGN KEY ("confirmation_receipt_id") REFERENCES yanshi_identity."command_receipts" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."purpose_tickets" ADD CONSTRAINT "purpose_tickets_fk_0" FOREIGN KEY ("challenge_id") REFERENCES yanshi_identity."verification_challenges" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."purpose_tickets" ADD CONSTRAINT "purpose_tickets_fk_1" FOREIGN KEY ("intent_id") REFERENCES yanshi_identity."registration_intents" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."purpose_tickets" ADD CONSTRAINT "purpose_tickets_fk_2" FOREIGN KEY ("principal_id") REFERENCES yanshi_identity."principals" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."auth_target_guards" ADD CONSTRAINT "auth_target_guards_fk_0" FOREIGN KEY ("active_challenge_id") REFERENCES yanshi_identity."verification_challenges" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."auth_rate_attempts" ADD CONSTRAINT "auth_rate_attempts_fk_0" FOREIGN KEY ("challenge_id") REFERENCES yanshi_identity."verification_challenges" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."preauth_issue_receipts" ADD CONSTRAINT "preauth_issue_receipts_fk_0" FOREIGN KEY ("challenge_id") REFERENCES yanshi_identity."verification_challenges" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."legal_acceptances" ADD CONSTRAINT "legal_acceptances_fk_0" FOREIGN KEY ("principal_id") REFERENCES yanshi_identity."principals" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."legal_acceptances" ADD CONSTRAINT "legal_acceptances_fk_1" FOREIGN KEY ("document_id") REFERENCES yanshi_identity."legal_documents" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."legal_acceptances" ADD CONSTRAINT "legal_acceptances_fk_2" FOREIGN KEY ("intent_id") REFERENCES yanshi_identity."registration_intents" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."command_receipts" ADD CONSTRAINT "command_receipts_fk_0" FOREIGN KEY ("actor_id") REFERENCES yanshi_identity."principals" ("id") ON DELETE RESTRICT;

ALTER TABLE yanshi_identity."domain_outbox" ADD CONSTRAINT "domain_outbox_fk_0" FOREIGN KEY ("receipt_id") REFERENCES yanshi_identity."command_receipts" ("id") ON DELETE RESTRICT;

CREATE UNIQUE INDEX auth_password_active ON yanshi_identity.auth_credentials(identity_id) WHERE kind = 'password' AND status = 'active';

CREATE UNIQUE INDEX refresh_one_root ON yanshi_identity.refresh_credentials(session_id) WHERE parent_id IS NULL;

CREATE UNIQUE INDEX refresh_one_live ON yanshi_identity.refresh_credentials(family_id) WHERE consumed_at IS NULL AND revoked_at IS NULL;

CREATE UNIQUE INDEX registration_policy_singleton ON yanshi_identity.auth_registration_policy_guard ((true));

CREATE FUNCTION yanshi_identity.reject_guarded_change() RETURNS trigger
LANGUAGE plpgsql
AS $guard$
BEGIN
  RAISE check_violation USING MESSAGE = TG_ARGV[0],
    SCHEMA = TG_TABLE_SCHEMA, TABLE = TG_TABLE_NAME, CONSTRAINT = TG_NAME;
END;
$guard$;

CREATE TRIGGER identity_binding_immutable BEFORE UPDATE ON yanshi_identity.auth_identities
FOR EACH ROW WHEN (ROW(OLD.principal_id, OLD.issuer, OLD.app_namespace, OLD.subject_digest, OLD.normalization_version) IS DISTINCT FROM ROW(NEW.principal_id, NEW.issuer, NEW.app_namespace, NEW.subject_digest, NEW.normalization_version))
EXECUTE FUNCTION yanshi_identity.reject_guarded_change('Identity bindings and normalization version are immutable');

CREATE TRIGGER identity_binding_no_delete BEFORE DELETE ON yanshi_identity.auth_identities
FOR EACH ROW
EXECUTE FUNCTION yanshi_identity.reject_guarded_change('Historical identity bindings cannot be removed and reassigned');

CREATE TRIGGER session_absolute_window_immutable BEFORE UPDATE ON yanshi_identity.auth_sessions
FOR EACH ROW WHEN (ROW(OLD.authenticated_at, OLD.expires_at) IS DISTINCT FROM ROW(NEW.authenticated_at, NEW.expires_at))
EXECUTE FUNCTION yanshi_identity.reject_guarded_change('The absolute session window is immutable');

CREATE TRIGGER session_activity_monotonic BEFORE UPDATE ON yanshi_identity.auth_sessions
FOR EACH ROW WHEN (NEW.last_activity_at < OLD.last_activity_at)
EXECUTE FUNCTION yanshi_identity.reject_guarded_change('Session activity cannot move backwards');

CREATE TRIGGER provider_version_immutable BEFORE UPDATE OR DELETE ON yanshi_identity.auth_provider_versions
FOR EACH ROW
EXECUTE FUNCTION yanshi_identity.reject_guarded_change('Provider versions are immutable');

CREATE TRIGGER legal_document_content_immutable BEFORE UPDATE ON yanshi_identity.legal_documents
FOR EACH ROW WHEN (ROW(OLD.id, OLD.document_key, OLD.version, OLD.content_ref, OLD.content_hash) IS DISTINCT FROM ROW(NEW.id, NEW.document_key, NEW.version, NEW.content_ref, NEW.content_hash))
EXECUTE FUNCTION yanshi_identity.reject_guarded_change('Legal document version content is immutable');

CREATE TRIGGER legal_document_no_delete BEFORE DELETE ON yanshi_identity.legal_documents
FOR EACH ROW
EXECUTE FUNCTION yanshi_identity.reject_guarded_change('Legal document versions cannot be removed and reused');

CREATE TRIGGER legal_acceptance_immutable BEFORE UPDATE OR DELETE ON yanshi_identity.legal_acceptances
FOR EACH ROW
EXECUTE FUNCTION yanshi_identity.reject_guarded_change('Legal acceptances are immutable');

CREATE TRIGGER registration_policy_id_immutable BEFORE UPDATE ON yanshi_identity.auth_registration_policy_guard
FOR EACH ROW WHEN (ROW(OLD.id) IS DISTINCT FROM ROW(NEW.id))
EXECUTE FUNCTION yanshi_identity.reject_guarded_change('The registration policy guard ID is immutable');

CREATE TRIGGER registration_policy_no_delete BEFORE DELETE ON yanshi_identity.auth_registration_policy_guard
FOR EACH ROW
EXECUTE FUNCTION yanshi_identity.reject_guarded_change('The registration policy guard must remain available after initialization');

COMMIT;
