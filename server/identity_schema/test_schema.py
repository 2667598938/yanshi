"""A1 physical contract validation, using a real disposable PostgreSQL database."""
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import unittest

from generate import APPROVED_PARAMETERS, CONTRACT, SCHEMA, render

HERE = Path(__file__).resolve().parent


class GeneratedMigrationTests(unittest.TestCase):
    def test_checked_in_artifacts_match_contract(self):
        contract = json.loads(CONTRACT.read_text(encoding='utf-8'))
        for name, expected in zip(
            ['001-up.sql', '001-down.sql', 'foreign-keys.mmd'], render(contract)
        ):
            self.assertEqual((HERE / name).read_text(encoding='utf-8'), expected)
        self.assertEqual(len(contract['tables']), 22)
        self.assertEqual(sum(len(t['fields']) for t in contract['tables']), 246)
        manifest = json.loads((HERE / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['contract_sha256'], hashlib.sha256(CONTRACT.read_text(encoding='utf-8').encode('utf-8')).hexdigest())
        archive_manifest = json.loads((CONTRACT.parent.parent / 'manifest.json').read_text(encoding='utf-8'))
        archived = next(item for item in archive_manifest['files'] if item['path'] == 'contracts/database-field-contract.candidate.json')
        self.assertEqual(manifest['contract_sha256'], archived['sha256'])
        admission = json.loads((APPROVED_PARAMETERS.parent.parent / 'manifest.json').read_text(encoding='utf-8'))
        parameters = next(item for item in admission['files'] if item['path'] == 'contracts/approved-parameters.json')
        self.assertEqual(hashlib.sha256(APPROVED_PARAMETERS.read_text(encoding='utf-8').encode()).hexdigest(), parameters['sha256'])


@unittest.skipUnless(os.environ.get('IDENTITY_PG_TEST') == '1', 'requires disposable PostgreSQL')
class PostgreSQLMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Never accept a production DSN. CI creates this local database solely
        # for these tests. PGPASSWORD is supplied through the environment.
        if os.environ.get('PGHOST') not in {'localhost', '127.0.0.1'}:
            raise RuntimeError('Only loopback PostgreSQL test instances are permitted')
        if os.environ.get('PGDATABASE') != 'yanshi_identity_test':
            raise RuntimeError('Refusing a database not named yanshi_identity_test')
        if os.environ.get('PGUSER') != 'identity_test':
            raise RuntimeError('Refusing a role not named identity_test')
        cls.assert_connection()
        cls.sql("CREATE TABLE public.legacy_sentinel (id integer PRIMARY KEY, value text); INSERT INTO public.legacy_sentinel VALUES (1, 'unchanged');")

    @classmethod
    def assert_connection(cls):
        actual = cls.sql("SELECT current_database() || '|' || current_user || '|' || (inet_server_addr() IS NOT NULL)::text")
        # Port mapping may report a container-side private server address.
        # The client endpoint is fixed numerically below; require TCP here.
        if actual != 'yanshi_identity_test|identity_test|true':
            raise RuntimeError('PostgreSQL connection did not match the disposable test target')

    @staticmethod
    def sql(statement=None, success=True, sqlstate=None, constraint=None, file=None):
        port = os.environ.get('PGPORT', '5432')
        if not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
            raise RuntimeError('Invalid PostgreSQL test port')
        # Do not inherit libpq connection overrides such as PGHOSTADDR,
        # PGSERVICE, PGOPTIONS or PGPASSFILE from the execution host.
        environment = {key: os.environ[key] for key in ('PATH', 'SYSTEMROOT', 'LANG', 'LC_ALL') if key in os.environ}
        environment.update(PGPASSWORD=os.environ.get('PGPASSWORD', ''), PGCONNECT_TIMEOUT='5')
        result = subprocess.run(
            ['psql', '-X', '-h', '127.0.0.1', '-p', port, '-d', 'yanshi_identity_test', '-U', 'identity_test', '-v', 'ON_ERROR_STOP=1', '-v', 'VERBOSITY=verbose', '-At'] + (['-f', str(file)] if file else ['-c', statement]),
            capture_output=True, text=True, check=False, env=environment, timeout=30,
        )
        if success and result.returncode:
            raise AssertionError(result.stderr)
        if not success and result.returncode == 0:
            raise AssertionError('Expected PostgreSQL to reject this statement')
        if not success and sqlstate and f'ERROR:  {sqlstate}:' not in result.stderr:
            raise AssertionError(f'Expected SQLSTATE {sqlstate}: {result.stderr}')
        if not success and constraint and constraint not in result.stderr:
            raise AssertionError(f'Expected constraint {constraint}: {result.stderr}')
        return result.stdout.strip()

    def test_full_migration_contract_and_restrictive_rollback(self):
        sql = self.sql
        contract = json.loads(CONTRACT.read_text(encoding='utf-8'))
        upgrade = HERE / '001-up.sql'
        downgrade = HERE / '001-down.sql'
        sql(file=upgrade)
        actual = json.loads(sql("SELECT json_agg(row_to_json(c)) FROM (SELECT table_name,column_name,data_type,is_nullable FROM information_schema.columns WHERE table_schema='yanshi_identity' ORDER BY table_name,ordinal_position) c"))
        types = {'UUID': 'uuid', 'TIMESTAMPTZ': 'timestamp with time zone', 'BIGINT': 'bigint', 'INTEGER': 'integer', 'TEXT': 'text', 'BYTEA': 'bytea', 'JSONB': 'jsonb', 'BOOLEAN': 'boolean'}
        expected = [dict(table_name=t['table'], column_name=f['name'], data_type=types[f['type']], is_nullable='YES' if f['nullable'] else 'NO') for t in sorted(contract['tables'], key=lambda t: t['table']) for f in t['fields']]
        self.assertEqual(actual, expected)
        fk_count = sql("SELECT count(*) FROM pg_constraint WHERE connamespace='yanshi_identity'::regnamespace AND contype='f'")
        self.assertEqual(int(fk_count), sum(len(t['foreign_keys']) for t in contract['tables']))
        self.assertEqual(sql("SELECT count(*) FROM pg_constraint WHERE connamespace='yanshi_identity'::regnamespace AND contype='f' AND confdeltype <> 'r'"), '0')
        actual_fks = json.loads(sql("""
            SELECT json_agg(row_to_json(f)) FROM (
              SELECT src.relname AS table_name, c.conname AS constraint_name,
                dst.relname AS target_table, ns.nspname AS target_schema,
                (SELECT json_agg(a.attname ORDER BY k.ord)
                 FROM unnest(c.conkey) WITH ORDINALITY AS k(num,ord)
                 JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=k.num) AS columns,
                (SELECT json_agg(a.attname ORDER BY k.ord)
                 FROM unnest(c.confkey) WITH ORDINALITY AS k(num,ord)
                 JOIN pg_attribute a ON a.attrelid=c.confrelid AND a.attnum=k.num) AS target_columns
              FROM pg_constraint c
              JOIN pg_class src ON src.oid=c.conrelid
              JOIN pg_class dst ON dst.oid=c.confrelid
              JOIN pg_namespace ns ON ns.oid=dst.relnamespace
              WHERE c.connamespace='yanshi_identity'::regnamespace AND c.contype='f'
              ORDER BY src.relname,c.conname
            ) f
        """))
        expected_fks = [dict(table_name=t['table'], constraint_name=f"{t['table']}_fk_{i}", target_table=fk['target'], target_schema=SCHEMA, columns=fk['columns'], target_columns=fk['target_columns']) for t in sorted(contract['tables'], key=lambda t: t['table']) for i, fk in enumerate(t['foreign_keys'])]
        self.assertEqual(actual_fks, expected_fks)
        actual_keys = json.loads(sql("""
            SELECT json_agg(row_to_json(k)) FROM (
              SELECT t.relname AS table_name, c.contype::text AS kind,
                (SELECT json_agg(a.attname ORDER BY p.ord)
                 FROM unnest(c.conkey) WITH ORDINALITY AS p(num,ord)
                 JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=p.num) AS columns
              FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid
              WHERE c.connamespace='yanshi_identity'::regnamespace AND c.contype IN ('p','u')
            ) k
        """))
        expected_keys = [dict(table_name=t['table'], kind=kind, columns=fields) for t in contract['tables'] for kind, fields in [('p', t['primary_key'])] + [('u', key.split(',')) for key in t['unique']]]
        self.assertEqual(sorted(actual_keys, key=lambda x: json.dumps(x, sort_keys=True)), sorted(expected_keys, key=lambda x: json.dumps(x, sort_keys=True)))
        actual_indexes = json.loads(sql("""
            SELECT json_agg(row_to_json(idx)) FROM (
              SELECT i.relname AS name, t.relname AS table_name,
                x.indisunique AS unique, x.indisvalid AS valid,
                x.indisready AS ready, pg_get_expr(x.indpred,x.indrelid) AS predicate,
                (SELECT json_agg(a.attname ORDER BY p.ord)
                 FROM unnest(x.indkey) WITH ORDINALITY AS p(num,ord)
                 JOIN pg_attribute a ON a.attrelid=x.indrelid AND a.attnum=p.num) AS columns
              FROM pg_index x JOIN pg_class i ON i.oid=x.indexrelid
              JOIN pg_class t ON t.oid=x.indrelid
              WHERE t.relnamespace='yanshi_identity'::regnamespace
              AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid=x.indexrelid AND c.contype IN ('p','u'))
            ) idx
        """))
        expected_indexes = [dict(name=f"{t['table']}_idx_{i}", table_name=t['table'], unique=False, valid=True, ready=True, predicate=None, columns=index.split(',')) for t in contract['tables'] for i, index in enumerate(t['indexes']) if not index.startswith('按')]
        for name, table, fields, predicate in [
            ('auth_password_active', 'auth_credentials', ['identity_id'], "kind = 'password' AND status = 'active'"),
            ('refresh_one_root', 'refresh_credentials', ['session_id'], 'parent_id IS NULL'),
            ('refresh_one_live', 'refresh_credentials', ['family_id'], 'consumed_at IS NULL AND revoked_at IS NULL'),
        ]:
            expected_indexes.append(dict(name=name, table_name=table, unique=True, valid=True, ready=True, predicate=predicate, columns=fields))
        def normalized_indexes(items):
            for item in items:
                if item['predicate']:
                    item['predicate'] = re.sub(r'[()\s]', '', item['predicate'].replace('::text', '')).lower()
            return sorted(items, key=lambda x: x['name'])
        # Additional business-constraint indexes are verified by their own tests.
        expected_names = {item['name'] for item in expected_indexes}
        self.assertEqual(normalized_indexes([item for item in actual_indexes if item['name'] in expected_names]), normalized_indexes(expected_indexes))
        # Composite ownership FK must reject a credential for another principal.
        sql("INSERT INTO yanshi_identity.principals(id,kind,status,auth_epoch,permission_epoch) VALUES ('00000000-0000-0000-0000-000000000001','user','active',0,0),('00000000-0000-0000-0000-000000000002','user','active',0,0)")
        sql("INSERT INTO yanshi_identity.auth_identities(id,principal_id,provider_key,issuer,app_namespace,subject_digest,status,normalization_version) VALUES ('00000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000001','synthetic','email','test',decode('01','hex'),'pending','v1')")
        # PHC-shaped synthetic bytes are not used for authentication or KDF tests.
        phc = "convert_to('$argon2id$v=19$m=65536,t=3,p=1$c3ludGhldGlj$ZmFrZWhhc2g','UTF8')"
        credential = "INSERT INTO yanshi_identity.auth_credentials(principal_id,identity_id,kind,status,secret_digest,metadata) VALUES ('%s','00000000-0000-0000-0000-000000000003','password','active'," + phc + ",'{}')"
        sql(credential % '00000000-0000-0000-0000-000000000002', success=False, sqlstate='23503', constraint='auth_credentials_fk_1')
        sql(credential % '00000000-0000-0000-0000-000000000001')
        sql(credential % '00000000-0000-0000-0000-000000000001', success=False, sqlstate='23505', constraint='auth_password_active')
        sql("INSERT INTO yanshi_identity.principals(kind,status,auth_epoch,permission_epoch,revision) VALUES ('user','active',0,0,-1)", success=False, sqlstate='23514', constraint='principals_revision_check')
        sql("INSERT INTO yanshi_identity.devices(id,principal_id,device_key,label,platform) VALUES ('00000000-0000-0000-0000-000000000004','00000000-0000-0000-0000-000000000001','synthetic-device','Test device','test')")
        sql("INSERT INTO yanshi_identity.auth_sessions(id,principal_id,device_id,audience,auth_epoch,permission_epoch,authenticated_at,expires_at,status,last_activity_at) VALUES ('00000000-0000-0000-0000-000000000005','00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000004','user',0,0,'2026-12-06T00:00:00Z','2027-01-05T00:00:00Z','active','2026-12-06T00:00:00Z')")
        root = "INSERT INTO yanshi_identity.refresh_credentials(id,principal_id,session_id,family_id,token_digest,parent_id,issued_at,expires_at) VALUES ('%s','00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000005','%s',decode('%s','hex'),%s,'2026-12-06T00:00:00Z','2026-12-07T00:00:00Z')"
        family = '00000000-0000-0000-0000-000000000010'
        root_id = '00000000-0000-0000-0000-000000000011'
        sql(root % (root_id, family, '01', 'NULL'))
        sql(root % ('00000000-0000-0000-0000-000000000012','00000000-0000-0000-0000-000000000020','02','NULL'), success=False, sqlstate='23505', constraint='refresh_one_root')
        child = root % ('00000000-0000-0000-0000-000000000013', family, '03', "'" + root_id + "'")
        sql(child, success=False, sqlstate='23505', constraint='refresh_one_live')
        # Consume then rotate in one transaction; a live child is now legal.
        sql("BEGIN; UPDATE yanshi_identity.refresh_credentials SET consumed_at='2026-12-06T00:00:01Z' WHERE id='" + root_id + "'; " + child + '; COMMIT;')
        self.assertEqual(sql('SELECT count(*) FROM yanshi_identity.refresh_credentials'), '2')
        # A duplicate upgrade fails atomically, never overwrites existing data.
        sql(file=upgrade, success=False, sqlstate='42P06')
        self.assertEqual(sql('SELECT count(*) FROM yanshi_identity.principals'), '2')
        # Unexpected dependency must block rollback rather than cascade away.
        sql('CREATE VIEW public.identity_dependency AS SELECT id FROM yanshi_identity.principals')
        sql(file=downgrade, success=False, sqlstate='2BP01')
        self.assertEqual(sql('SELECT count(*) FROM yanshi_identity.principals'), '2')
        self.assertEqual(sql("SELECT count(*) FROM pg_constraint WHERE connamespace='yanshi_identity'::regnamespace AND contype='f'"), fk_count)
        self.assertEqual(sql('SELECT count(*) FROM yanshi_identity.domain_outbox'), '0')
        sql('DROP VIEW public.identity_dependency')
        sql(file=downgrade)
        self.assertEqual(sql("SELECT count(*) FROM pg_namespace WHERE nspname='yanshi_identity'"), '0')
        self.assertEqual(sql('SELECT value FROM public.legacy_sentinel WHERE id=1'), 'unchanged')
        # Second clean migration verifies rollback leaves no hidden artifacts.
        sql(file=upgrade)
        sql(file=downgrade)
        sql('DROP TABLE public.legacy_sentinel')
        print('A1 physical contract: 22 tables, 246 fields; FK isolation, unique index, migration/rollback and legacy sentinel passed')


if __name__ == '__main__':
    unittest.main(verbosity=2)
