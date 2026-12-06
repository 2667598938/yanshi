"""Compare the migrated PostgreSQL catalog to the pinned A1 field and FK contract."""

import json
from pathlib import Path

import psycopg

contract_file = Path('docs/specification-baseline/review-archives/R1-01A-handoff/contracts/database-field-contract.candidate.json')
tables = json.loads(contract_file.read_text())['tables']
expected_columns = {
    (table['table'], position, field['name'], field['type'].upper(), field['nullable'])
    for table in tables
    for position, field in enumerate(table['fields'], 1)
}
extra = [('refresh_credentials', len(next(t['fields'] for t in tables
                                          if t['table'] == 'refresh_credentials')) + 1,
          'csrf_digest', 'BYTEA', False)]
expected_fks = {
    (table['table'], tuple(fk['columns']), fk['target'], tuple(fk['target_columns']), fk['on_delete'])
    for table in tables for fk in table['foreign_keys']
}
type_names = {'TIMESTAMP WITH TIME ZONE': 'TIMESTAMPTZ', 'CHARACTER VARYING': 'VARCHAR'}

with psycopg.connect('host=/tmp/yanshi-a1-pg-socket dbname=yanshi_a1_synthetic user=yanshi_a1') as conn:
    assert conn.execute("SELECT current_setting('data_directory'), current_setting('listen_addresses')").fetchone() == (
        '/tmp/yanshi-id-pg-data', '',
    )
    columns = conn.execute("""
        SELECT c.relname, a.attnum, a.attname, upper(format_type(a.atttypid, a.atttypmod)), NOT a.attnotnull
        FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='yanshi_a1' AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped
    """).fetchall()
    actual_columns = {(table, pos, field, type_names.get(kind, kind), nullable)
                      for table, pos, field, kind, nullable in columns}
    expected = expected_columns | set(extra)
    assert actual_columns == expected, (sorted(expected - actual_columns), sorted(actual_columns - expected))
    assert {row[0] for row in actual_columns} == {table['table'] for table in tables}
    fks = conn.execute("""
        SELECT src.relname, dst.relname, dns.nspname,
            (SELECT array_agg(a.attname ORDER BY k.nr) FROM unnest(f.conkey) WITH ORDINALITY AS k(att, nr)
              JOIN pg_attribute a ON a.attrelid=f.conrelid AND a.attnum=k.att),
            (SELECT array_agg(a.attname ORDER BY k.nr) FROM unnest(f.confkey) WITH ORDINALITY AS k(att, nr)
              JOIN pg_attribute a ON a.attrelid=f.confrelid AND a.attnum=k.att),
            f.confdeltype
        FROM pg_constraint f JOIN pg_class src ON src.oid=f.conrelid
        JOIN pg_namespace sns ON sns.oid=src.relnamespace
        JOIN pg_class dst ON dst.oid=f.confrelid
        JOIN pg_namespace dns ON dns.oid=dst.relnamespace
        WHERE f.contype='f' AND sns.nspname='yanshi_a1'
    """).fetchall()
    assert all(schema == 'yanshi_a1' and delete == 'r' for _, _, schema, _, _, delete in fks)
    actual_fks = {(src, tuple(keys), dst, tuple(refs), 'RESTRICT') for src, dst, _, keys, refs, _ in fks}
    assert actual_fks == expected_fks, (sorted(expected_fks - actual_fks), sorted(actual_fks - expected_fks))
    print(f'{len(tables)} tables, {len(expected_columns)} base columns + {len(extra)} migration column, '
          f'{len(fks)} matching foreign keys; all target the synthetic schema')
