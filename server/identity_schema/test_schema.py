"""A1 physical contract validation, using a real disposable PostgreSQL database."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest

from generate import CONTRACT, SCHEMA, render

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
        cls.sql("CREATE TABLE public.legacy_sentinel (id integer PRIMARY KEY, value text); INSERT INTO public.legacy_sentinel VALUES (1, 'unchanged');")

    @staticmethod
    def sql(statement, success=True):
        result = subprocess.run(
            ['psql', '-X', '-v', 'ON_ERROR_STOP=1', '-At', '-c', statement],
            capture_output=True, text=True, check=False,
        )
        if success and result.returncode:
            raise AssertionError(result.stderr)
        if not success and result.returncode == 0:
            raise AssertionError('Expected PostgreSQL to reject this statement')
        return result.stdout.strip()

    def test_full_migration_contract_and_restrictive_rollback(self):
        sql = self.sql
        contract = json.loads(CONTRACT.read_text(encoding='utf-8'))
        upgrade = (HERE / '001-up.sql').read_text(encoding='utf-8')
        downgrade = (HERE / '001-down.sql').read_text(encoding='utf-8')
        sql(upgrade)
        actual = json.loads(sql("SELECT json_agg(row_to_json(c)) FROM (SELECT table_name,column_name,data_type,is_nullable FROM information_schema.columns WHERE table_schema='yanshi_identity' ORDER BY table_name,ordinal_position) c"))
        types = {'UUID': 'uuid', 'TIMESTAMPTZ': 'timestamp with time zone', 'BIGINT': 'bigint', 'INTEGER': 'integer', 'TEXT': 'text', 'BYTEA': 'bytea', 'JSONB': 'jsonb', 'BOOLEAN': 'boolean'}
        expected = [dict(table_name=t['table'], column_name=f['name'], data_type=types[f['type']], is_nullable='YES' if f['nullable'] else 'NO') for t in sorted(contract['tables'], key=lambda t: t['table']) for f in t['fields']]
        self.assertEqual(actual, expected)
        fk_count = sql("SELECT count(*) FROM pg_constraint WHERE connamespace='yanshi_identity'::regnamespace AND contype='f'")
        self.assertEqual(int(fk_count), sum(len(t['foreign_keys']) for t in contract['tables']))
        self.assertEqual(sql("SELECT count(*) FROM pg_constraint WHERE connamespace='yanshi_identity'::regnamespace AND contype='f' AND confdeltype <> 'r'"), '0')
        # Composite ownership FK must reject a credential for another principal.
        sql("INSERT INTO yanshi_identity.principals(id,kind,status,auth_epoch,permission_epoch) VALUES ('00000000-0000-0000-0000-000000000001','user','active',0,0),('00000000-0000-0000-0000-000000000002','user','active',0,0)")
        sql("INSERT INTO yanshi_identity.auth_identities(id,principal_id,provider_key,issuer,app_namespace,subject_digest,status,normalization_version) VALUES ('00000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000001','synthetic','email','test',decode('01','hex'),'pending','v1')")
        sql("INSERT INTO yanshi_identity.auth_credentials(principal_id,identity_id,kind,status,metadata) VALUES ('00000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000003','password','active','{}')", success=False)
        sql("INSERT INTO yanshi_identity.auth_credentials(principal_id,identity_id,kind,status,metadata) VALUES ('00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000003','password','active','{}')")
        sql("INSERT INTO yanshi_identity.auth_credentials(principal_id,identity_id,kind,status,metadata) VALUES ('00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000003','password','active','{}')", success=False)
        sql("INSERT INTO yanshi_identity.principals(kind,status,auth_epoch,permission_epoch,revision) VALUES ('user','active',0,0,-1)", success=False)
        # A duplicate upgrade fails atomically, never overwrites existing data.
        sql(upgrade, success=False)
        self.assertEqual(sql('SELECT count(*) FROM yanshi_identity.principals'), '2')
        # Unexpected dependency must block rollback rather than cascade away.
        sql('CREATE VIEW public.identity_dependency AS SELECT id FROM yanshi_identity.principals')
        sql(downgrade, success=False)
        self.assertEqual(sql('SELECT count(*) FROM yanshi_identity.principals'), '2')
        sql('DROP VIEW public.identity_dependency')
        sql(downgrade)
        self.assertEqual(sql("SELECT count(*) FROM pg_namespace WHERE nspname='yanshi_identity'"), '0')
        self.assertEqual(sql('SELECT value FROM public.legacy_sentinel WHERE id=1'), 'unchanged')
        # Second clean migration verifies rollback leaves no hidden artifacts.
        sql(upgrade)
        sql(downgrade)
        print('A1 physical contract: 22 tables, 246 fields; FK isolation, unique index, migration/rollback and legacy sentinel passed')


if __name__ == '__main__':
    unittest.main(verbosity=2)
