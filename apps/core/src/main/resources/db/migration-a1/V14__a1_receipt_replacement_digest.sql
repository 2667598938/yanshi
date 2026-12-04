-- AUTH-A1 C5-R7-09 (audit F09): convert historical REPLACEMENT_REQUIRED
-- receipts to digest storage.
--
-- V12 converted the intent table and widened a1_auth_receipts.result_ref, but
-- receipts written by the pre-V12 code still hold the RAW 26-char replacement
-- ref in result_ref. A database reader could redeem that credential (revoke
-- one of the user's sessions and mint a new one), which is exactly the risk
-- V12 was meant to close.
--
-- Scope is precise so no other receipt semantics change:
--   command = 'login'  — only the login flow writes REPLACEMENT_REQUIRED;
--   state   = 'REPLACEMENT_REQUIRED';
--   CHAR_LENGTH(result_ref) = 26 — raw refs are ULIDs (26 chars); digests are
--     64-char SHA-256 hex. The length filter makes the UPDATE idempotent:
--     converted rows become 64 chars and a re-run cannot touch them, and
--     receipts already holding a digest (written after V12) are skipped.
--
-- The converted value SHA2(CONCAT('replacement:', result_ref), 256) equals the
-- replacement_digest V12 stored in the intent table, so the login replay path
-- (which reads result_ref as a digest and calls requireReplacementIntentValid)
-- keeps working for historical receipts.
--
-- A single UPDATE is atomic in InnoDB: an interrupted run leaves either the
-- old or the new value, never a partial conversion, and the length filter
-- makes the re-run a no-op. A1MigrationRehearsalTest seeds a raw historical
-- receipt and asserts the digest and the replay linkage survive.

UPDATE a1_auth_receipts
   SET result_ref = SHA2(CONCAT('replacement:', result_ref), 256)
 WHERE command = 'login'
   AND state = 'REPLACEMENT_REQUIRED'
   AND result_ref IS NOT NULL
   AND CHAR_LENGTH(result_ref) = 26;
