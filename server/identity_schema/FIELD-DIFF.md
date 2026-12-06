# A1 字段来源对照

源提交 `48944773788c6272a5b5b9af120f000d91b87b1f`。按 Git blob 核对规范 70 和 75 与交接合同登记的摘要一致。对 22 张表的 246 个字段逐项比较名称、顺序、类型、可空性和来源。源表字段全部保留。下表列出候选合同新增字段，其中新增表的全部字段均为新增。

| 表 | 源规范 | 原字段数 | 候选新增字段 |
|---|---|---:|---|
| `principals` | 70 | 8 | — |
| `accounts` | 70 | 8 | — |
| `auth_identities` | 70 | 12 | normalization_version |
| `auth_credentials` | 70 | 13 | — |
| `devices` | 70 | 9 | — |
| `auth_sessions` | 70 | 14 | last_activity_at, csrf_digest |
| `refresh_credentials` | 70 | 12 | — |
| `access_credentials` | 新增表 | 0 | id, created_at, revision, principal_id, session_id, token_digest, issued_at, expires_at, auth_epoch, permission_epoch, audience, revoked_at |
| `auth_providers` | 70 | 8 | — |
| `auth_provider_versions` | 70 | 9 | — |
| `verification_challenges` | 70 | 15 | normalized_target_cipher, normalization_version |
| `verification_deliveries` | 70 | 12 | — |
| `registration_intents` | 70 | 13 | — |
| `purpose_tickets` | 新增表 | 0 | id, created_at, revision, ticket_digest, purpose, challenge_id, intent_id, verified_identity_digest, principal_id, audience, issued_at, expires_at, consumed_at, revoked_at, policy_version, binding_hash |
| `auth_target_guards` | 新增表 | 0 | id, created_at, revision, target_digest, purpose, active_challenge_id, normalization_version |
| `auth_rate_attempts` | 新增表 | 0 | id, created_at, revision, target_digest, purpose, challenge_id, kind, occurred_at, request_fingerprint |
| `auth_registration_policy_guard` | 新增表 | 0 | id, created_at, revision, current_policy_version, active_legal_set_version, active_legal_ids, registration_open |
| `preauth_issue_receipts` | 新增表 | 0 | id, created_at, revision, target_digest, purpose, idempotency_key, request_hash, challenge_id, expires_at |
| `legal_documents` | 70 | 9 | — |
| `legal_acceptances` | 70 | 8 | — |
| `command_receipts` | 75 | 12 | — |
| `domain_outbox` | 75 | 19 | — |

旧 ORM 的用户、凭据与会话表位于 `server/app/models`。本次只创建 `yanshi_identity` 独立结构。旧库数据回填与生产切换尚未执行。
