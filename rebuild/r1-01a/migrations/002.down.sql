BEGIN;
ALTER TABLE yanshi_a1.refresh_credentials DROP COLUMN csrf_digest;
COMMIT;
