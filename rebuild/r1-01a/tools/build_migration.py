"""Render the reviewed field contract; business guards remain in command transactions."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
d = json.loads((ROOT / 'evidence/field-inventory.json').read_text())
checks = {
 'principals': ["kind = 'user'", "status IN ('active','disabled')", 'auth_epoch >= 0', 'permission_epoch >= 0'],
 'auth_identities': ["status <> 'active' OR verified_at IS NOT NULL"],
 'auth_credentials': ["kind = 'password'", 'identity_id IS NOT NULL', 'secret_digest IS NOT NULL AND public_key IS NULL AND secret_ref IS NULL', "jsonb_typeof(metadata) = 'object'"],
 'auth_sessions': ["audience = 'user'", 'mfa_at IS NULL', "expires_at = authenticated_at + interval '30 days'", 'last_activity_at >= authenticated_at AND last_activity_at <= expires_at', "status = 'active' OR csrf_digest IS NULL", 'auth_epoch >= 0', 'permission_epoch >= 0'],
 'refresh_credentials': ['parent_id IS DISTINCT FROM id', 'expires_at > issued_at'],
 'access_credentials': ["expires_at > issued_at AND expires_at <= issued_at + interval '600 seconds'"],
 'verification_challenges': ['principal_id IS NULL', 'attempts BETWEEN 0 AND 5', "expires_at = issued_at + interval '300 seconds'"],
 'auth_target_guards': ["purpose <> '__all__' OR active_challenge_id IS NULL"],
 'purpose_tickets': ["purpose IN ('registration_verify','registration_confirm')", "(purpose = 'registration_confirm') = (intent_id IS NOT NULL)", "audience = 'user'", "expires_at > issued_at AND expires_at <= issued_at + interval '300 seconds'"],
 'registration_intents': ["(status = 'created' AND account_id IS NOT NULL AND confirmed_at IS NOT NULL AND confirmation_receipt_id IS NOT NULL AND confirm_key IS NOT NULL AND confirm_hash IS NOT NULL) OR (status <> 'created' AND account_id IS NULL AND confirmed_at IS NULL AND confirmation_receipt_id IS NULL)"],
 'auth_registration_policy_guard': ["id = '00000000-0000-0000-0000-000000000001'::uuid", "jsonb_typeof(active_legal_ids) = 'array'", 'current_policy_version >= 0', 'active_legal_set_version >= 0'],
}
up=['BEGIN;', 'CREATE SCHEMA yanshi_a1;', 'SET LOCAL search_path = yanshi_a1, pg_catalog;', "SET LOCAL timezone = 'UTC';"]
down=['BEGIN;', 'SET LOCAL search_path = yanshi_a1, pg_catalog;']
for t in d['tables']:
 name=t['table']; columns=[]
 for f in t['fields']:
  default={'server_uuid':'gen_random_uuid()', 'server_utc':'CURRENT_TIMESTAMP','0':'0'}.get(f['default_candidate'])
  columns.append(f"{f['name']} {f['type']}" + (' NOT NULL' if not f['nullable'] else '') + (f' DEFAULT {default}' if default else ''))
 columns += ['PRIMARY KEY ('+','.join(t['primary_key'])+')', 'CHECK (revision >= 0)']
 columns += ['UNIQUE ('+u+')' for u in t['unique']]
 columns += ['CHECK ('+c+')' for c in checks.get(name,[])]
 up.append('CREATE TABLE '+name+' (\n  '+',\n  '.join(columns)+'\n);')
 for i, cols in enumerate(t['indexes']):
  if cols == '按主键/唯一键': continue
  up.append(f'CREATE INDEX {name}_idx_{i} ON {name} ({cols});')
for t in d['tables']:
 for i,fk in enumerate(t['foreign_keys']):
  cname=f"{t['table']}_fk_{i}"
  up.append(f"ALTER TABLE {t['table']} ADD CONSTRAINT {cname} FOREIGN KEY ({','.join(fk['columns'])}) REFERENCES {fk['target']} ({','.join(fk['target_columns'])}) ON DELETE RESTRICT;")
  down.append(f"ALTER TABLE {t['table']} DROP CONSTRAINT {cname};")
up += ["CREATE UNIQUE INDEX credentials_one_active_password ON auth_credentials(identity_id) WHERE kind = 'password' AND status = 'active';", 'CREATE UNIQUE INDEX refresh_one_root ON refresh_credentials(session_id) WHERE parent_id IS NULL;', 'CREATE UNIQUE INDEX refresh_one_live ON refresh_credentials(family_id) WHERE consumed_at IS NULL AND revoked_at IS NULL;', 'COMMIT;']
for t in reversed(d['tables']): down.append(f"DROP TABLE {t['table']};")
down += ['DROP SCHEMA yanshi_a1;', 'COMMIT;']
(ROOT/'migrations/001.up.sql').write_text('\n'.join(up)+'\n')
(ROOT/'migrations/001.down.sql').write_text('\n'.join(down)+'\n')
print('Rendered 22 tables; migration draft requires runtime validation.')
