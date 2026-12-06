"""Physicalize the pinned A1 field contract into an isolated PostgreSQL schema.

This migration is separate from the legacy Alembic chain. No application route
loads it, and no existing database is upgraded automatically.
"""
import hashlib
import json
from pathlib import Path

if __package__:
    from .constraints import checks, guard_statements
else:
    from constraints import checks, guard_statements

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / 'docs/specification-baseline/review-archives/R1-01A-handoff/contracts/database-field-contract.candidate.json'
APPROVED_PARAMETERS = ROOT / 'docs/specification-baseline/review-archives/R1-01A-admission/contracts/approved-parameters.json'
SCHEMA = 'yanshi_identity'


def quote(value):
    if not value.replace('_', '').isalnum():
        raise ValueError(f'Invalid identifier: {value!r}')
    return '"' + value + '"'


def columns(values):
    return ', '.join(quote(value) for value in values)


def qualified(table):
    return f'{SCHEMA}.{quote(table)}'


def render(contract):
    tables = contract['tables']
    table_checks = checks(json.loads(APPROVED_PARAMETERS.read_text(encoding='utf-8')))
    upgrade = ['BEGIN;', "SET LOCAL lock_timeout = '5s';", 'CREATE SCHEMA yanshi_identity;']
    foreign_keys = []
    graph = []
    for table in tables:
        name = table['table']
        definitions = []
        for field in table['fields']:
            definition = f"{quote(field['name'])} {field['type']}"
            if not field['nullable']:
                definition += ' NOT NULL'
            if field['name'] == 'id':
                definition += ' DEFAULT gen_random_uuid()'
            elif field['name'] == 'created_at':
                definition += ' DEFAULT CURRENT_TIMESTAMP'
            elif field['name'] == 'revision':
                definition += ' DEFAULT 0 CHECK (revision >= 0)'
            definitions.append(definition)
        definitions.append(f"PRIMARY KEY ({columns(table['primary_key'])})")
        for unique in table['unique']:
            definitions.append(f"UNIQUE ({columns(unique.split(','))})")
        for constraint, condition in table_checks.get(name, {}).items():
            definitions.append(f'CONSTRAINT {quote(constraint)} CHECK ({condition})')
        upgrade.append(f'CREATE TABLE {qualified(name)} (\n  ' + ',\n  '.join(definitions) + '\n);')
        for index, fk in enumerate(table['foreign_keys']):
            constraint = f'{name}_fk_{index}'
            foreign_keys.append((name, constraint))
            graph.append(f"  {name} --> {fk['target']}")
        for index, fields in enumerate(table['indexes']):
            if fields.startswith('按'):
                continue
            upgrade.append(f'CREATE INDEX {quote(name + "_idx_" + str(index))} ON {qualified(name)} ({columns(fields.split(","))});')
    # All tables exist before adding FKs, including the provider/version cycle.
    for table in tables:
        for index, fk in enumerate(table['foreign_keys']):
            if fk['on_delete'] != 'RESTRICT':
                raise ValueError('A1 requires restrictive foreign keys')
            upgrade.append(f"ALTER TABLE {qualified(table['table'])} ADD CONSTRAINT {quote(table['table'] + '_fk_' + str(index))} FOREIGN KEY ({columns(fk['columns'])}) REFERENCES {qualified(fk['target'])} ({columns(fk['target_columns'])}) ON DELETE RESTRICT;")
    upgrade.extend([
        "CREATE UNIQUE INDEX auth_password_active ON yanshi_identity.auth_credentials(identity_id) WHERE kind = 'password' AND status = 'active';",
        'CREATE UNIQUE INDEX refresh_one_root ON yanshi_identity.refresh_credentials(session_id) WHERE parent_id IS NULL;',
        'CREATE UNIQUE INDEX refresh_one_live ON yanshi_identity.refresh_credentials(family_id) WHERE consumed_at IS NULL AND revoked_at IS NULL;',
    ])
    upgrade.extend(guard_statements(SCHEMA))
    upgrade.append('COMMIT;')
    downgrade = ['BEGIN;', "SET LOCAL lock_timeout = '5s';"]
    for table, constraint in reversed(foreign_keys):
        downgrade.append(f'ALTER TABLE {qualified(table)} DROP CONSTRAINT {quote(constraint)};')
    for table in reversed(tables):
        downgrade.append(f"DROP TABLE {qualified(table['table'])};")
    downgrade.append(f'DROP FUNCTION {SCHEMA}.reject_guarded_change();')
    # No CASCADE: unexpected dependents cause the entire rollback to abort.
    downgrade.extend(['DROP SCHEMA yanshi_identity;', 'COMMIT;'])
    return '\n\n'.join(upgrade) + '\n', '\n'.join(downgrade) + '\n', 'graph LR\n' + '\n'.join(graph) + '\n'


def main():
    # Git may check out CRLF on Windows; pin the repository's LF text bytes.
    raw = CONTRACT.read_text(encoding='utf-8').encode('utf-8')
    contract = json.loads(raw)
    upgrade, downgrade, graph = render(contract)
    destination = Path(__file__).resolve().parent
    for name, data in [('001-up.sql', upgrade), ('001-down.sql', downgrade), ('foreign-keys.mmd', graph)]:
        (destination / name).write_text(data, encoding='utf-8', newline='\n')
    manifest = {
        'task_id': 'D-A1',
        'contract_path': str(CONTRACT.relative_to(ROOT)).replace('\\', '/'),
        'contract_sha256': hashlib.sha256(raw).hexdigest(),
        'table_count': len(contract['tables']),
        'field_count': sum(len(t['fields']) for t in contract['tables']),
        'runtime_status': 'not_run',
        'scope': 'isolated PostgreSQL physical fields, keys and indexes only',
        'remaining': 'Business checks, registered JSON shapes, cross-row guards, runtime migration evidence and independent audit remain required before A1 acceptance.',
    }
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
