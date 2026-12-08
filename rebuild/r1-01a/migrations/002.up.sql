BEGIN;
SET LOCAL search_path=yanshi_a1,pg_catalog;
LOCK TABLE refresh_credentials IN ACCESS EXCLUSIVE MODE;
DO $preflight$
BEGIN
    IF EXISTS (SELECT FROM refresh_credentials) THEN
        RAISE EXCEPTION 'Migration 002 requires a fresh synthetic credential set';
    END IF;
END;
$preflight$;
ALTER TABLE refresh_credentials ADD COLUMN csrf_digest BYTEA NOT NULL
    CHECK (octet_length(csrf_digest)=32);
COMMIT;
