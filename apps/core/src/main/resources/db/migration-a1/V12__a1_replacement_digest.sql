-- AUTH-A1 C5-R6-04 / R5-05: store the replacement credential as a digest only.
--
-- a1_auth_replacement_intents.replacement_ref held the raw bearer credential,
-- and a1_auth_receipts.result_ref repeated it for the login command. Masking
-- one public GET did not remove the credential from the tables, so a database
-- reader could redeem the intent (revoke one of the user's sessions and mint a
-- new one).
--
-- Both locations now hold SHA2(CONCAT('replacement:', replacement_ref), 256).
-- The raw ref exists only in the response that created it; a replayed login
-- re-arms the same intent with a fresh ref (AuthService.rotateReplacementRef)
-- instead of reading a stored one. Existing intents are converted in place so
-- an in-flight replacement is not lost on upgrade.
--
-- C5-R7-10 (audit F10): as with V10, every statement below is conditional on
-- the schema state it finds, so a run interrupted between statements is
-- recovered by re-running the whole script — the re-run recomputes the digest
-- from the still-present raw column (never double-hashing), skips steps that
-- already ran, and re-executes the rest. A1MigrationFaultInjectionTest
-- interrupts this script after every statement boundary and proves recovery.
--
-- The receipts table itself is NOT digest-converted here — historical
-- REPLACEMENT_REQUIRED receipts still hold the 26-char raw ref after the
-- column is widened. V14 converts those rows (audit F09).

-- 1) intents: add the digest column (skip if a crashed run already added it).
SET @ddl = (SELECT IF(COUNT(*) = 0,
    'ALTER TABLE a1_auth_replacement_intents ADD COLUMN replacement_digest CHAR(64) NULL AFTER environment',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_replacement_intents'
      AND column_name = 'replacement_digest');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 2) intents: convert in place. Re-running recomputes the same digest from
--    the still-present raw column, never double-hashing.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'UPDATE a1_auth_replacement_intents SET replacement_digest = SHA2(CONCAT(''replacement:'', replacement_ref), 256)',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_replacement_intents'
      AND column_name = 'replacement_ref');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 3) intents: tighten to NOT NULL once every row carries a digest.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'ALTER TABLE a1_auth_replacement_intents MODIFY COLUMN replacement_digest CHAR(64) NOT NULL',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_replacement_intents'
      AND column_name = 'replacement_digest' AND is_nullable = 'YES');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 4) intents: swap the primary key onto the digest.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'ALTER TABLE a1_auth_replacement_intents DROP PRIMARY KEY, ADD PRIMARY KEY (environment, replacement_digest)',
    'SELECT 1')
    FROM information_schema.statistics
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_replacement_intents'
      AND index_name = 'PRIMARY' AND column_name = 'replacement_ref');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 5) intents: drop the raw credential only after the digest is authoritative.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'ALTER TABLE a1_auth_replacement_intents DROP COLUMN replacement_ref',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_replacement_intents'
      AND column_name = 'replacement_ref');
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;

-- 6) receipts: result_ref is CHAR(26): enough for a ULID, too short for the
--    64-char digest the login command now stores.
SET @ddl = (SELECT IF(COUNT(*) > 0,
    'ALTER TABLE a1_auth_receipts MODIFY COLUMN result_ref CHAR(64) NULL',
    'SELECT 1')
    FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'a1_auth_receipts'
      AND column_name = 'result_ref' AND character_maximum_length < 64);
PREPARE step FROM @ddl;
EXECUTE step;
DEALLOCATE PREPARE step;
