# A1 外键关系

```mermaid
flowchart LR
  accounts -->|principal_id| principals
  auth_identities -->|principal_id| principals
  auth_credentials -->|principal_id| principals
  auth_credentials -->|principal_id,identity_id| auth_identities
  devices -->|principal_id| principals
  auth_sessions -->|principal_id| principals
  auth_sessions -->|principal_id,device_id| devices
  auth_sessions -->|principal_id,identity_id| auth_identities
  refresh_credentials -->|principal_id,session_id| auth_sessions
  refresh_credentials -->|principal_id,session_id,family_id,parent_id| refresh_credentials
  access_credentials -->|principal_id,session_id| auth_sessions
  auth_providers -->|id,active_version| auth_provider_versions
  auth_provider_versions -->|provider_id| auth_providers
  verification_challenges -->|principal_id| principals
  verification_deliveries -->|challenge_id| verification_challenges
  verification_deliveries -->|provider_version_id| auth_provider_versions
  registration_intents -->|challenge_id| verification_challenges
  registration_intents -->|account_id| accounts
  registration_intents -->|confirmation_receipt_id| command_receipts
  purpose_tickets -->|challenge_id| verification_challenges
  purpose_tickets -->|intent_id| registration_intents
  purpose_tickets -->|principal_id| principals
  auth_target_guards -->|active_challenge_id| verification_challenges
  auth_rate_attempts -->|challenge_id| verification_challenges
  preauth_issue_receipts -->|challenge_id| verification_challenges
  legal_acceptances -->|principal_id| principals
  legal_acceptances -->|document_id| legal_documents
  legal_acceptances -->|intent_id| registration_intents
  command_receipts -->|actor_id| principals
  domain_outbox -->|receipt_id| command_receipts
```

关系环通过先建表、后添加外键处理；不关闭引用完整性。
跨行归属、挑战证明链与锁顺序仍需事务守卫和真实 PostgreSQL 验收。
