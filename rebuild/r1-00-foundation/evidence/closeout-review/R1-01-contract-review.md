# R1-01 identity contract candidate review
Base dfc9d4ac90f5a092b0c08899e9411e5c790b6eb7; Yanshi only. 24 primary F5 requirements; 22 operation records, 151 original field positions, 19 prior resolution records, 27 candidate column checks (spec70). Field-trace registration checked, not complete seven-volume OAS validation. 5 adjacent identity operations registered separately, not silently expanded. JSON contains guards, transactions, failure paths and required tests; all business results not_run. All nine F0 gates remain blocked.

| operation | group | scope |
|---|---|---|
| public.experience.get | ACCESS | R1-08；基础游客壳先行 |
| catalog.institutions.list | ACCESS | R1-02 |
| identity.providers.list | S01 | F0-A02/A04/A07 |
| identity.challenge.issue | S01 | F0-A02 |
| identity.challenge.verify | S01 | F0-A02/A08 |
| identity.registration.intent | S02 | F0-A02 |
| identity.registration.confirm | S02 | F0-A02；礼包后续域 |
| identity.login | S03 | F0-A02/A03 |
| identity.session.refresh | S03 | F0-A03 |
| identity.recovery.initiate | S05 | F0-A06 |
| identity.recovery.complete | S05 | F0-A03/A06 |
| identity.sessions.list | S06 | F0-A03 |
| identity.session.revoke | S06 | F0-A03/A08 |
| identity.bindings.list | S04 | F0-A05 |
| identity.binding.add | S04 | F0-A04/A05 |
| identity.binding.replace | S04 | F0-A05 |
| identity.binding.unlink | S04 | F0-A05 |
| identity.deletion.request | S07 | F0-A09；R1-07 |
| identity.owner.login | S03 | F0-A07 |
| identity.owner.recovery_assist | S05 | F0-A06/A07 |
| focus.lease.acquire | ACCESS | R1-04 |
| identity.legal.list | S02 | F0-A01/A02 |

No formal OAS or migration changes. Actual channels, OTP/password/session parameters, MFA, independent review and retention need approval. TX01/TX02 candidate unified lock order needs global lock graph and real concurrent tests. R1-02 catalog/R1-04 focus/R1-07 data rights independently admitted. No-channel recovery, cross-account identity transfer and unverified providers closed. Separate implementation approval after A00-08.
