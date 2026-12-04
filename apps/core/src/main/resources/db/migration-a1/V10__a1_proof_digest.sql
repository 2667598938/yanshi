-- AUTH-A1 C5-R6-01: digest-only proof storage WITHOUT dropping existing data.
--
-- The previous version of this script dropped and recreated a1_auth_proofs and
-- a1_auth_proof_consumptions. On any database that already held an open proof or
-- consumption-audit rows that destroyed them, and because MySQL DDL is not
-- transactional an interruption in the middle left the schema half-migrated
-- with no recoverable state. Audit C5-R6-01 (P1) rejected that shape for the
-- formal upgrade path.
--
-- C5-R7-10 (audit F10) rejected the follow-up shape as well: a plain
-- multi-statement script could not be re-run after a crash between two
-- statements ("Duplicate column name", "Unknown column") and left the database
-- permanently un-migratable. This version makes EVERY statement conditional on
-- the schema state it finds, so an interrupted run resumes by re-running the
-- whole script:
--
--   ADD COLUMN    skipped when the digest column already exists;
--   UPDATE        re-executed only while the raw proof_ref column still
--                 exists, and recomputes the same value from it, so repeating
--                 it cannot double-hash;
--   MODIFY NULL   skipped when the column is already NOT NULL;
--   PK swap       skipped when the primary key no longer contains proof_ref;
--   DROP COLUMN   skipped when the raw column is already gone.
--
-- proof_digest = SHA2(CONCAT('proof:', proof_ref), 256) — the same digest
-- AuthService computes when a client presents a proof, so a proof issued
-- before the migration stays redeemable and the consumption ledger keeps
-- every row. The raw credential column is dropped only after the digest
-- column is NOT NULL and carries the converted value.
--
-- Checksum note (C5-R7-10): no formal environment has applied an earlier
-- V10 (A0/A1 acceptance unsigned, MySQL 8 rehearsal not yet run); disposable
-- dev schemas that recorded the previous checksum sync with `flyway repair`.
-- The schema and data outcome of this version is identical to the old one on
-- an uninterrupted run.
--
-- Rehearsal evidence: A1MigrationRehearsalTest seeds a V9-shaped schema with
-- live proofs and ledger rows, migrates to the current head and asserts the
-- row counts and digests survive. A1MigrationFaultInjectionTest interrupts
-- this script after every statement boundary and proves the re-run recovers.

-- 1) proofs: add the digest column (skip if a crashed run already added it).
SET @ddl = (SELECT IF(COUNT(*) = 0,
    'ALTER TABLE a1_auth_proofs ADD COLUMN proof_digest CHAR(64) NULL AFTER environment',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_proofs'
      AND column_name = 'proof_digest');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 2) proofs: convert in place. Re-running recomputes the same digest from the
--    still-present raw column, never double-hashing.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'UPDATE a1_auth_proofs SET proof_digest = SHA2(CONCAT(''proof:'', proof_ref), 256)',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_proofs'
      AND column_name = 'proof_ref');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 3) proofs: tighten to NOT NULL once every row carries a digest.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'ALTER TABLE a1_auth_proofs MODIFY COLUMN proof_digest CHAR(64) NOT NULL',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_proofs'
      AND column_name = 'proof_digest' AND is_nullable = 'YES');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 4) proofs: swap the primary key onto the digest.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'ALTER TABLE a1_auth_proofs DROP PRIMARY KEY, ADD PRIMARY KEY (environment, proof_digest)',
    'SELECT 1')
    FROM information_schema.statistics
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_proofs'
      AND index_name = 'PRIMARY' AND column_name = 'proof_ref');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 5) proofs: drop the raw credential only after the digest is authoritative.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'ALTER TABLE a1_auth_proofs DROP COLUMN proof_ref',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_proofs'
      AND column_name = 'proof_ref');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 6) consumption ledger: add the digest column.
SET @ddl = (SELECT IF(COUNT(*) = 0,
    'ALTER TABLE a1_auth_proof_consumptions ADD COLUMN proof_digest CHAR(64) NULL AFTER environment',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_proof_consumptions'
      AND column_name = 'proof_digest');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 7) consumption ledger: convert in place (idempotent while proof_ref exists).
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'UPDATE a1_auth_proof_consumptions SET proof_digest = SHA2(CONCAT(''proof:'', proof_ref), 256)',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_proof_consumptions'
      AND column_name = 'proof_ref');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 8) consumption ledger: tighten to NOT NULL.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'ALTER TABLE a1_auth_proof_consumptions MODIFY COLUMN proof_digest CHAR(64) NOT NULL',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_proof_consumptions'
      AND column_name = 'proof_digest' AND is_nullable = 'YES');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 9) consumption ledger: swap the primary key onto the digest.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'ALTER TABLE a1_auth_proof_consumptions DROP PRIMARY KEY, ADD PRIMARY KEY (environment, proof_digest)',
    'SELECT 1')
    FROM information_schema.statistics
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_proof_consumptions'
      AND index_name = 'PRIMARY' AND column_name = 'proof_ref');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 10) consumption ledger: drop the raw credential column.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'ALTER TABLE a1_auth_proof_consumptions DROP COLUMN proof_ref',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_proof_consumptions'
      AND column_name = 'proof_ref');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;
