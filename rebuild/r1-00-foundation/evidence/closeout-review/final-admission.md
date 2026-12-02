# R1-00 final admission audit (2026-12-02)

Main: 6bcca995ad06fbd6ce70957b9f18da62e758d63f; tested branch head: 6d2f2325754baabc0ba4767ab2e41018d24c435e.

## Evidence
- First original CI 46806643999 success, eight actual PG/Redis checks plus Vue runtime. ZIP retained exact.
- Closeout 46809714341 failure; Python sysfs check, npm config duplicate, object cleanup permissions. Raw artifact retained; no failure erased.
- Retest 46810075474 success, actual 19-wheel hash-locked clean install, pip check and 21 Python tests; Vue 3.5.44 / Vite 8.3.5 / TypeScript 5.8.3, npm lock 67 entries, offline npm ci and strict typecheck/build; real Garage S3 six checks, actual PostgreSQL worker four checks; cgroups 512MiB/1CPU/128 PIDs, no network/ports. Artifact 15569254788 SHA256 d03f9b9d879613057fb7692bb2ac789cb8419cf55e6032c27a551b40bbe18d31, Git blob 6b652876649d07619753e3d9d3c17293cf046a5d.

## Admission
| Gate | Status | Evidence/remaining |
|---|---|---|
| A00-01 | pass | real parent ancestry and original files unchanged; branch-only writes |
| A00-02 | partial | Python 19-wheel Linux amd64 CPython 3.13 lock committed and clean installed; npm 67-entry lock preserved in artifact and npm ci offline tested, future CI does not yet consume immutable prior npm lock; license and production/platform review pending |
| A00-03 | partial | actual offline subprocess netns, non-root execution and service cgroups/no ports passed; hosted runner itself online for authorized dependency acquisition; full secret scan and broader environment review not evidenced |
| A00-04 | pass | prior actual PostgreSQL rollback, unique, atomic receipt/outbox, two connections lock/CAS; current independent worker crash and replay |
| A00-05 | partial | actual CI successful for tested SHA; branch metadata says protection disabled and no required contexts; no settings changes; required checks enforcement not verified |
| A00-06 | pass | original codegen rejection re-run; B08 remains open |
| A00-07 | pass | synthetic backup restore and original log policy tests passed; production RPO/RTO not approved |
| A00-08 | blocked | A00-02/03/05 remain partial; R1-01 independently requires F0 and specific contract approval |

## R1-01 preparation
24 primary requirements preserved in trace JSON; seven AUTH-S01–07 candidate contracts in closeout/R1-01-contract-preparation.md. F0-A01–09 remain blocked; B01 not closed. No identity business code. No production migrations or real channels.

## Reproduction and remaining bounded work
Python lock already fixed; npm package-lock.json is inside the exact successful ZIP. Reproduce with that file and npm ci, not fresh resolution. Future CI must pin it as input and review the observed toolchain licenses/platform scope. Verify required status checks via owner/read-only evidence, do not change repository protection without separate authorization. The hosted runner is not entirely network-disabled: dependency acquisition is allowed, offline commands and container network are isolated. Need limited final secret scan evidence and review before A00-08 pass. Action Node20 warnings remain. This is not a production readiness certificate.
