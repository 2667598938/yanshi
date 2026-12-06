\set ON_ERROR_STOP on
SELECT :'phase' = 'setup' AS setup, :'phase' = 'import' AS importing,
       :'phase' = 'verify' AS verifying
\gset

\if :setup
BEGIN;
CREATE SCHEMA learn014_probe;
SET LOCAL search_path TO learn014_probe, pg_catalog;

CREATE TABLE source_snapshots (
    source_system text NOT NULL,
    owner_key text NOT NULL,
    record_key text NOT NULL,
    revision integer NOT NULL,
    watermark integer NOT NULL,
    deleted boolean NOT NULL,
    raw_body text,
    PRIMARY KEY (source_system, owner_key, record_key, revision)
);
CREATE TABLE shadow_mistakes (
    source_system text NOT NULL,
    owner_key text NOT NULL,
    record_key text NOT NULL,
    subkey text NOT NULL,
    shadow_id text NOT NULL UNIQUE,
    source_revision integer NOT NULL,
    source_watermark integer NOT NULL,
    source_hash text NOT NULL,
    deleted boolean NOT NULL,
    legacy_body jsonb,
    PRIMARY KEY (source_system, owner_key, record_key, subkey),
    CHECK (deleted = (legacy_body IS NULL))
);
CREATE TABLE migration_exceptions (
    source_system text NOT NULL,
    owner_key text NOT NULL,
    record_key text NOT NULL,
    source_revision integer NOT NULL,
    source_hash text NOT NULL,
    reason text NOT NULL,
    PRIMARY KEY (source_system, owner_key, record_key, source_revision)
);
CREATE TABLE completed_imports (watermark integer PRIMARY KEY);
-- Sentinels for domain facts outside the shadow importer.
CREATE TABLE formal_occurrences (id text PRIMARY KEY);
CREATE TABLE formal_settlements (occurrence_id text PRIMARY KEY REFERENCES formal_occurrences(id));

INSERT INTO source_snapshots VALUES
    ('legacy', 'acct-a', 'same-id', 1, 10, false,
     '{"content":"alpha","history":[{"date":"2025-01-01","remembered":true}]}'),
    ('legacy', 'acct-b', 'same-id', 1, 10, false,
     '{"content":"beta","history":[]}'),
    ('legacy', 'acct-a', 'deleted-id', 2, 10, true, NULL),
    ('legacy', 'acct-a', 'broken-id', 1, 10, false, '{broken'),
    ('legacy', 'acct-b', 'odd-history', 1, 10, false, '{"history":"unknown"}'),
    ('legacy', 'acct-a', 'same-id', 2, 11, false,
     '{"content":"alpha edited","history":[{"date":"2025-01-01","remembered":true}]}'),
    ('legacy', 'acct-b', 'new-id', 1, 11, false, '{"content":"gamma","history":[]}'),
    ('legacy', 'acct-b', 'new-invalid', 1, 11, false, '[]');
COMMIT;
SELECT version();
\endif

SET search_path TO learn014_probe, pg_catalog;

\if :importing
BEGIN;
CREATE TEMP TABLE import_input ON COMMIT DROP AS
WITH source_at_watermark AS (
    SELECT DISTINCT ON (source_system, owner_key, record_key) *
      FROM source_snapshots
     WHERE watermark <= :watermark
     ORDER BY source_system, owner_key, record_key, revision DESC
), parsed AS (
    SELECT *, CASE WHEN NOT deleted AND raw_body IS JSON OBJECT
                   THEN raw_body::jsonb END AS body
      FROM source_at_watermark
)
SELECT source_system, owner_key, record_key, revision, watermark, deleted, body,
       encode(sha256(convert_to(jsonb_build_array(deleted, raw_body)::text, 'UTF8')), 'hex') AS source_hash,
       CASE WHEN deleted THEN NULL
            WHEN body IS NULL THEN 'unreadable_object'
            WHEN jsonb_typeof(body->'history') IS DISTINCT FROM 'array' THEN 'unrecognized_history'
       END AS exception_reason
  FROM parsed;

INSERT INTO shadow_mistakes
    (source_system, owner_key, record_key, subkey, shadow_id, source_revision,
     source_watermark, source_hash, deleted, legacy_body)
SELECT source_system, owner_key, record_key, 'mistake',
       encode(sha256(convert_to(
           jsonb_build_array(source_system, owner_key, record_key, 'mistake')::text, 'UTF8'
       )), 'hex'),
       revision, watermark, source_hash, deleted, body
  FROM import_input
 WHERE exception_reason IS NULL
ON CONFLICT (source_system, owner_key, record_key, subkey) DO UPDATE
   SET source_revision = EXCLUDED.source_revision,
       source_watermark = EXCLUDED.source_watermark,
       source_hash = EXCLUDED.source_hash,
       deleted = EXCLUDED.deleted,
       legacy_body = EXCLUDED.legacy_body
 WHERE EXCLUDED.source_revision > shadow_mistakes.source_revision;

INSERT INTO migration_exceptions
    (source_system, owner_key, record_key, source_revision, source_hash, reason)
SELECT source_system, owner_key, record_key, revision, source_hash, exception_reason
  FROM import_input
 WHERE exception_reason IS NOT NULL
ON CONFLICT (source_system, owner_key, record_key, source_revision) DO NOTHING;

INSERT INTO completed_imports VALUES (:watermark) ON CONFLICT DO NOTHING;
\if :inject_failure
DO $$
BEGIN
    RAISE EXCEPTION 'LEARN014_INJECTED after shadow, exception and watermark writes';
END
$$;
\endif
COMMIT;
\endif

\if :verifying
SELECT set_config('learn014.expected_watermark', :'watermark', false) AS expected_watermark;
SELECT owner_key, record_key, source_revision, deleted, shadow_id, source_hash
  FROM shadow_mistakes ORDER BY owner_key, record_key;
SELECT owner_key, record_key, reason FROM migration_exceptions ORDER BY owner_key, record_key;
SELECT (SELECT count(*) FROM shadow_mistakes WHERE NOT deleted) AS live,
       (SELECT count(*) FROM shadow_mistakes WHERE deleted) AS tombstones,
       (SELECT count(*) FROM migration_exceptions) AS exceptions,
       (SELECT array_agg(watermark ORDER BY watermark) FROM completed_imports) AS completed_watermarks,
       (SELECT count(*) FROM formal_occurrences) AS formal_occurrences,
       (SELECT count(*) FROM formal_settlements) AS formal_settlements;

DO $$
DECLARE
    extended boolean := current_setting('learn014.expected_watermark')::integer = 11;
BEGIN
    IF (SELECT count(*) FROM shadow_mistakes WHERE NOT deleted) <> (CASE WHEN extended THEN 3 ELSE 2 END)
       OR (SELECT count(*) FROM shadow_mistakes WHERE deleted) <> 1
       OR (SELECT count(*) FROM migration_exceptions) <> (CASE WHEN extended THEN 3 ELSE 2 END)
       OR (SELECT array_agg(watermark ORDER BY watermark) FROM completed_imports)
            IS DISTINCT FROM (CASE WHEN extended THEN ARRAY[10, 11] ELSE ARRAY[10] END)
       OR EXISTS (SELECT 1 FROM formal_occurrences)
       OR EXISTS (SELECT 1 FROM formal_settlements)
    THEN
        RAISE EXCEPTION 'unexpected reconciled counts';
    END IF;

    IF (SELECT count(DISTINCT shadow_id) FROM shadow_mistakes WHERE record_key = 'same-id') <> 2
       OR NOT EXISTS (
           SELECT 1 FROM shadow_mistakes WHERE owner_key = 'acct-a' AND record_key = 'deleted-id'
               AND deleted AND legacy_body IS NULL AND source_revision = 2
       )
       OR NOT EXISTS (
           SELECT 1 FROM shadow_mistakes WHERE owner_key = 'acct-a' AND record_key = 'same-id'
               AND source_revision = (CASE WHEN extended THEN 2 ELSE 1 END)
               AND legacy_body->>'content' = (CASE WHEN extended THEN 'alpha edited' ELSE 'alpha' END)
               AND legacy_body->'history' = '[{"date":"2025-01-01","remembered":true}]'::jsonb
       )
       OR NOT EXISTS (
           SELECT 1 FROM shadow_mistakes WHERE owner_key = 'acct-b' AND record_key = 'same-id'
               AND legacy_body->>'content' = 'beta' AND source_revision = 1
       )
       OR NOT EXISTS (
           SELECT 1 FROM migration_exceptions WHERE owner_key = 'acct-a'
               AND record_key = 'broken-id' AND reason = 'unreadable_object'
       )
       OR NOT EXISTS (
           SELECT 1 FROM migration_exceptions WHERE owner_key = 'acct-b'
               AND record_key = 'odd-history' AND reason = 'unrecognized_history'
       )
       OR (extended AND NOT EXISTS (
           SELECT 1 FROM migration_exceptions WHERE owner_key = 'acct-b'
               AND record_key = 'new-invalid' AND reason = 'unreadable_object'
       ))
    THEN
        RAISE EXCEPTION 'unexpected source mapping';
    END IF;
END
$$;
\endif

\if :setup
\elif :importing
\elif :verifying
\else
DO $$ BEGIN RAISE EXCEPTION 'unknown fixture phase'; END $$;
\endif
