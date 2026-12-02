-- Only allowed in the disposable R1-00 test database, not a formal migration.
DO $$ BEGIN
  IF current_database() <> 'yanshi_r1_probe' OR current_user <> 'r1probe' THEN
    RAISE EXCEPTION 'wrong synthetic database or role';
  END IF;
END $$;
CREATE SCHEMA r1_probe;
CREATE TABLE r1_probe.guard_counter (
  id integer PRIMARY KEY,
  rev bigint NOT NULL CHECK (rev >= 0),
  payload text NOT NULL
);
CREATE TABLE r1_probe.receipt_probe (
  probe_key text PRIMARY KEY,
  value integer NOT NULL CHECK (value >= 0)
);
CREATE TABLE r1_probe.outbox_probe (
  probe_key text PRIMARY KEY REFERENCES r1_probe.receipt_probe(probe_key),
  payload text NOT NULL
);
INSERT INTO r1_probe.guard_counter VALUES (1, 0, 'fixture');
