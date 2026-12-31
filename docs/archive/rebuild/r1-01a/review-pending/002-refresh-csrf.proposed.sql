-- PROPOSED ONLY. Owner decision pending. Not executed by migrate.py.
-- Apply only to a fresh isolated synthetic database, before creating credentials.
BEGIN;
SET LOCAL search_path=yanshi_a1,pg_catalog;
DO $$ BEGIN
 IF EXISTS(SELECT FROM refresh_credentials) THEN
  RAISE EXCEPTION 'Fresh synthetic credential set required; no fabricated backfill';
 END IF;
END $$;
ALTER TABLE refresh_credentials ADD COLUMN csrf_digest BYTEA NOT NULL;
ALTER TABLE refresh_credentials ADD CONSTRAINT refresh_csrf_digest_length CHECK (octet_length(csrf_digest)=32);
COMMIT;
-- Rollback: ALTER TABLE yanshi_a1.refresh_credentials DROP COLUMN csrf_digest;
