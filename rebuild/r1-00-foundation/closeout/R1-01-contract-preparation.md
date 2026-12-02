# R1-01 preparation only — no implementation
Authority: Yanshi spec/62 (blob d6fab03f12905c79d76fcf941ffbc7afd9b93dae), spec/145 (b9605522fdbd6dfb74578db62d983aae63020779), spec/149 (2767380669e41137cb5dffd52cc3bc4ac99f2ee8); F5 first-slice admission. Not StudyWeave/Yanxu. No F0 gate is closed by infrastructure tests.

| Candidate contract | Required before R1-01 implementation |
|---|---|
| AUTH-S01 | challenge issue/verify: purpose/channel/target/policy version, attempt budget, real provider and delivery evidence; OTP TTL and resend parameters unapproved |
| AUTH-S02 | registration confirm: verified proof separate from consumption; current terms and explicit user confirmation; unique identity and atomic account/receipt/outbox; no duplicate grant |
| AUTH-S03 | login/refresh: distinct principal/session/credential/audience, epoch, transport/cookie/CSRF/rotation/replay protocol to approve |
| AUTH-S04 | bind/replace/unlink: stable identifier lock ordering and last-method guard, two concurrent unlink negative case |
| AUTH-S05 | recovery: one-use proof, user sets password, old sessions revoked atomically; no-channel recovery disabled until independent review |
| AUTH-S06 | revoke: current authorization and shared linearization guard, stale token/stream/download rejection |
| AUTH-S07 | deletion: restrict first then domain receipts, tombstone and legal retention; free data rights |

F0-A01–09 remain blocked: project evidence, OTP, password/session, OAuth, binding, recovery, Owner MFA, stream/attachment tickets, deletion/retention. Only approved R0 decisions retained; no OTP numerical values or vendor assumptions imported. Need operation-specific OpenAPI/source fields, object authorization, state machines, idempotency, TX01/TX02 lock-order reconciliation and actual two-connection tests. Separate implementation approval after R1-00 admission. No real channels, passwords, accounts, production migrations or formal code generation in this commit.
