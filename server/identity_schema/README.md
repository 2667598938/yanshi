# A1 isolated PostgreSQL physical schema

Task: D-A1, physical field/key migration subtask. This is not final A1 acceptance.
Code parent: `cf308935f6f6606de06da60bd314bb6ee48d4ce8`.
The field contract is pinned by SHA-256 in `manifest.json`; its original candidate
document remains unchanged. Owner implementation/push authorization is recorded in
`docs/specification-baseline/management/AUTHORIZATION-LEDGER.json`.

`generate.py` physicalizes all 22 tables and 246 fields, ordinary unique keys,
indexes and restrictive FKs. FK creation follows table creation to support cycles.
The schema uses PostgreSQL UUID, timestamptz, bytea and JSONB types and server UUIDs.
It adds nonnegative revision checks, the three specified partial unique indexes,
approved row-level integrity and expiry checks, a registration policy singleton,
and triggers guarding immutable facts and monotonic session activity.
`foreign-keys.mmd` records every FK edge. These tables are new relative to the legacy
application: no legacy column or Alembic migration is changed.

The scripts run as one transaction in a new `yanshi_identity` schema. Duplicate
upgrade fails; rollback uses explicit FK/table drops and no CASCADE. Neither script
is imported by the application or executed on startup. Run only against a separate,
disposable PostgreSQL instance. No production deployment is enabled by this change.

Validation:

```sh
python server/identity_schema/generate.py
python -m unittest discover -s server/identity_schema -p 'test*.py' -v
```

Without `IDENTITY_PG_TEST=1`, only artifact consistency runs; PostgreSQL validation
is explicitly skipped. The Identity schema CI job creates its own PostgreSQL
service and runs the complete physical migration/rollback tests. Its test runner
requires a loopback host, database `yanshi_identity_test` and role `identity_test`.
The client uses a fixed numeric loopback address, filters libpq environment
overrides, and verifies the database and role before writing. No existing DSN is used.
The disposable CI password is a public test fixture, not a service credential.

Acceptance still outstanding: remaining business constraints and command guards,
registered JSON shapes, immutable records, temporal/epoch constraints, cross-row
facts, real concurrent command tests, complete field/FK audit evidence, and
independent review. No authentication operation or A2–A5 test is claimed complete.
`manifest.json` describes generation, not runtime test results; consult the actual
CI run for pass/fail evidence.

The original physical subtask passed PostgreSQL 17 run `47594680943` at code
`7d0c16f`; the expanded checks and tests require their own CI evidence. See
`INDEPENDENT-REVIEW.md` for the independent review of that fixed original revision,
and `A2-PREPARATION.md` for contract preparation; neither document claims A1
complete or T01–T21 executed.

The password CHECK validates PHC shape only. The authentication implementation
must use a KDF library to parse and verify the version, encoding and bounded cost.
The account deletion-state values remain unfrozen and are not enforced here.
