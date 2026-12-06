\set ON_ERROR_STOP on
SELECT :'phase' = 'setup' AS setup, :'phase' = 'writer' AS writer,
       :'phase' = 'contender' AS contender, :'phase' = 'verify' AS verify,
       :'phase' = 'rollback' AS inject_failure
\gset

\if :setup
BEGIN;
CREATE SCHEMA learn012_probe;
SET LOCAL search_path TO learn012_probe, pg_catalog;

CREATE TABLE review_targets (id integer PRIMARY KEY);
CREATE TABLE review_cycles (
    id integer PRIMARY KEY,
    target_id integer NOT NULL REFERENCES review_targets(id)
);
CREATE TABLE review_occurrences (
    id integer PRIMARY KEY,
    cycle_id integer NOT NULL REFERENCES review_cycles(id),
    ordinal integer NOT NULL,
    settled boolean NOT NULL DEFAULT false,
    CONSTRAINT occurrence_cycle_ordinal UNIQUE (cycle_id, ordinal)
);
CREATE TABLE review_attempts (
    id integer PRIMARY KEY,
    occurrence_id integer REFERENCES review_occurrences(id)
);
CREATE TABLE review_settlements (
    occurrence_id integer NOT NULL REFERENCES review_occurrences(id),
    attempt_id integer NOT NULL REFERENCES review_attempts(id),
    CONSTRAINT settlement_per_occurrence UNIQUE (occurrence_id)
);
CREATE TABLE outbox_events (
    occurrence_id integer PRIMARY KEY REFERENCES review_occurrences(id)
);

INSERT INTO review_targets VALUES (1), (2);
INSERT INTO review_cycles VALUES (1, 1), (2, 2);
INSERT INTO review_occurrences (id, cycle_id, ordinal) VALUES (11, 1, 1), (21, 2, 1);
COMMIT;
SELECT version();
\endif

SET search_path TO learn012_probe, pg_catalog;
SELECT :'phase' AS phase, pg_backend_pid() AS backend_pid;

\if :writer
\set cycle 1
\set occurrence 11
\set next_occurrence 12
\endif
\if :inject_failure
\set cycle 2
\set occurrence 21
\set next_occurrence 22
\endif

\if :writer
\set writes true
\elif :inject_failure
\set writes true
\else
\set writes false
\endif

\if :writes
BEGIN;
SELECT id FROM review_targets WHERE id = :cycle FOR UPDATE;
SELECT id FROM review_cycles WHERE id = :cycle FOR UPDATE;
SELECT id FROM review_occurrences WHERE id = :occurrence FOR UPDATE;
INSERT INTO review_attempts VALUES (:occurrence, :occurrence);
INSERT INTO review_settlements VALUES (:occurrence, :occurrence);
UPDATE review_occurrences SET settled = true WHERE id = :occurrence;
INSERT INTO review_occurrences (id, cycle_id, ordinal) VALUES (:next_occurrence, :cycle, 2);
INSERT INTO outbox_events VALUES (:occurrence);
\if :inject_failure
DO $$
BEGIN
    RAISE EXCEPTION 'LEARN012_TX05_INJECTED after attempt, settlement, next occurrence and outbox';
END
$$;
\else
-- The observer releases this transaction only after detecting the contender's lock wait.
\prompt 'Writer staged. Wait for release on standard input. ' release
COMMIT;
\endif
\endif

\if :contender
BEGIN;
SELECT id FROM review_targets WHERE id = 1 FOR UPDATE;
SELECT id FROM review_cycles WHERE id = 1 FOR UPDATE;
SELECT settled AS committed_state FROM review_occurrences WHERE id = 11 FOR UPDATE;
DO $$
DECLARE
    rejected_constraint text;
BEGIN
    IF (SELECT settled FROM review_occurrences WHERE id = 11) IS DISTINCT FROM true THEN
        RAISE EXCEPTION 'contender could not observe the committed occurrence';
    END IF;

    BEGIN
        INSERT INTO review_attempts VALUES (111, 11);
        INSERT INTO review_settlements VALUES (11, 111);
        RAISE EXCEPTION 'duplicate settlement was accepted';
    EXCEPTION WHEN unique_violation THEN
        GET STACKED DIAGNOSTICS rejected_constraint = CONSTRAINT_NAME;
        IF rejected_constraint <> 'settlement_per_occurrence' THEN RAISE; END IF;
        RAISE NOTICE 'SQLSTATE 23505 from %', rejected_constraint;
    END;

    BEGIN
        INSERT INTO review_occurrences (id, cycle_id, ordinal) VALUES (112, 1, 2);
        RAISE EXCEPTION 'duplicate next ordinal was accepted';
    EXCEPTION WHEN unique_violation THEN
        GET STACKED DIAGNOSTICS rejected_constraint = CONSTRAINT_NAME;
        IF rejected_constraint <> 'occurrence_cycle_ordinal' THEN RAISE; END IF;
        RAISE NOTICE 'SQLSTATE 23505 from %', rejected_constraint;
    END;
END
$$;
COMMIT;
-- A separate practice attempt has no formal occurrence.
INSERT INTO review_attempts VALUES (999, NULL);
\endif

\if :verify
CREATE TEMP VIEW probe_counts AS
SELECT c.id AS cycle,
       (SELECT count(*) FROM review_occurrences o
         WHERE o.cycle_id = c.id AND o.ordinal = 1 AND o.settled) AS original_settled,
       (SELECT count(*) FROM review_attempts a JOIN review_occurrences o ON o.id = a.occurrence_id
         WHERE o.cycle_id = c.id) AS attempts,
       (SELECT count(*) FROM review_settlements s JOIN review_occurrences o ON o.id = s.occurrence_id
         WHERE o.cycle_id = c.id) AS settlements,
       (SELECT count(*) FROM review_occurrences o
         WHERE o.cycle_id = c.id AND o.ordinal > 1) AS next_occurrences,
       (SELECT count(*) FROM outbox_events e JOIN review_occurrences o ON o.id = e.occurrence_id
         WHERE o.cycle_id = c.id) AS outbox
  FROM review_cycles c;
TABLE probe_counts ORDER BY cycle;
SELECT count(*) AS practice_attempts FROM review_attempts WHERE occurrence_id IS NULL;
DO $$
BEGIN
    IF (SELECT jsonb_agg(to_jsonb(p) ORDER BY p.cycle) FROM probe_counts p) IS DISTINCT FROM
       '[{"cycle":1,"original_settled":1,"attempts":1,"settlements":1,"next_occurrences":1,"outbox":1},
         {"cycle":2,"original_settled":0,"attempts":0,"settlements":0,"next_occurrences":0,"outbox":0}]'::jsonb
       OR (SELECT count(*) FROM review_attempts WHERE occurrence_id IS NULL) <> 1
       OR NOT EXISTS (SELECT 1 FROM review_occurrences WHERE id = 21 AND NOT settled)
       OR NOT EXISTS (SELECT 1 FROM review_occurrences WHERE id = 12 AND ordinal = 2)
    THEN
        RAISE EXCEPTION 'unexpected persisted state';
    END IF;
END
$$;
\endif
