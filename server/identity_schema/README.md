# A1 isolated PostgreSQL physical schema

Task: D-A1, physical field/key migration subtask. This is not final A1 acceptance.
Code parent: `cf308935f6f6606de06da60bd314bb6ee48d4ce8`.
The field contract is pinned by SHA-256 in `manifest.json`; its original candidate
document remains unchanged. Owner implementation/push authorization is recorded in
`docs/specification-baseline/management/AUTHORIZATION-LEDGER.json`.

`generate.py` physicalizes all 22 tables and 246 fields, ordinary unique keys,
indexes and restrictive FKs. FK creation follows table creation to support cycles.
The schema uses PostgreSQL UUID, timestamptz, bytea and JSONB types and server UUIDs.
It adds nonnegative revision checks and the three specified partial unique indexes.
`foreign-keys.mmd` records every FK edge. These tables are new relative to the legacy
application: no legacy column or Alembic migration is changed.

The scripts run as one transaction in a new `yanshi_identity` schema. Duplicate
upgrade fails; rollback uses explicit FK/table drops and no CASCADE. Neither script
is imported by the application or executed on startup. Run only against a separate,
disposable PostgreSQL instance. No production deployment is enabled by this change.

Validation:

```sh
python server/identity_schema/generate.py
python server/identity_schema/test_schema.py
```

Without `IDENTITY_PG_TEST=1`, only artifact consistency runs; PostgreSQL validation
is explicitly skipped. The Identity schema CI job creates its own PostgreSQL
service and runs the complete physical migration/rollback tests. Its test runner
requires a loopback host and database `yanshi_identity_test`. No existing DSN is used.
The disposable CI password is a public test fixture, not a service credential.

Acceptance still outstanding: full business CHECK/trigger and command guards,
registered JSON shapes, immutable records, temporal/epoch constraints, cross-row
facts, real concurrent command tests, complete field/FK audit evidence, and
independent review. No authentication operation or A2–A5 test is claimed complete.
`manifest.json` describes generation, not runtime test results; consult the actual
CI run for pass/fail evidence.
