# Unbound R1 — release candidate checkpoint (2026-12-09)

Status: **INTEGRATION_CANDIDATE / NOT_PRODUCTION_READY**.

Base main: ece858010d78e327713c86dc09732d0ec9900be1.
Frontend implementation checkpoint: 573e91ac633c7c3dc4fb4be2597d43f8ce61ca0b.
At checkpoint: 26 changed files, 28 commits ahead and zero behind main.

## Actual integration
- Approved AI archive cae2f003a1f519c902b1d672d676023cf3ba72fb, renderer derived from preview blob fa533d7210361d050696f7150d149e6ecff61414. All 24 drawing modes retained. Only real idle/upload/voice-processing/document-request/thinking/streaming states bound initially; do not fabricate other task events.
- Wallet summary reflects backend available units, not supplier token counts. No fabricated total or percentage.
- Login visual scene from approved login V4, adapted to latest authentication view. Current 30-day remember option and server channel gating remain. Original more-method modal still requires policy-safe integration.
- Approved space R1 view, authenticated route and navigation. Civil service remains closed; no shared-data fiction.
- Home visual stylesheet and album controls adapted to latest homepage, keeping real records and notice placement. Not all original R3 fixture interactions integrated.
- Admin navigation directly includes all 16 actual administrator routes. Existing access checks retained.
- Light card foundation, scoped motion cleanup, Unbound defaults and existing logo. Published admin appearance config remains authoritative.

## Verification
Remote readback of renderer and key modified components; mocked Canvas execution passed 24 modes at four elapsed times, with 23 transition snapshots. The checked-in Vitest regression test has not been executed in a full checkout. Static source checks confirmed auth remember/control gating, space route, nav registration, home notice and album pause. No physical browser or full Vue build evidence for this candidate yet.

## Remaining release gates
- Main CI run 48281589418 failed backend tests and container health due to missing bleach in requirements.lock. requirements.txt and lock drift must be reconciled with verified hashes; do not bypass --require-hashes or vulnerability checks.
- Approved focus candidate 88653964b6f68f3b58a4c485c4cfe3c771303768 needs current-main rebase, timer/store and synchronization compatibility verification.
- Home approved design branch is 55 commits ahead and 11 behind main (merge base 4bb15f9aff7abf229f6b4b6b22a38c05c81e0188 at inspection). Contains cumulative historical feature changes, not a safe wholesale merge. Preserve newer auth, notice, commerce, support, rich text and other main changes; reconcile conflicts before integration.
- Complete remaining page-specific visual/interaction design and genuine AI event bindings, modal integration, icon provenance and responsive verification. Do not describe R1 as entire frontend completed.
- Run npm ci, npm test, npm run build, security audits, backend tests, migrations, Docker smoke, staging real browser checks and production backup/rollback rehearsal before deployment.

No merge into main or production deployment was performed.
