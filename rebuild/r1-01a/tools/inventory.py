"""Read immutable specification bytes and produce the A1 review inventory."""
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile
import io

SPEC = Path('/workspace/yanshi/docs/specification-baseline')
OUT = Path(__file__).resolve().parents[1] / 'evidence'
OUT.mkdir(exist_ok=True)
contract = json.loads((SPEC / 'review-archives/R1-01A-handoff/contracts/database-field-contract.candidate.json').read_bytes())
blobs = {}
for key, sha in contract['source_blobs'].items():
    raw = subprocess.check_output(['git', '-C', str(SPEC.parents[1]), 'cat-file', 'blob', sha])
    blobs[key] = {'git_blob': sha, 'sha256': hashlib.sha256(raw).hexdigest()}
    (OUT / (key + '.source.md')).write_bytes(raw)
checks = []
for package in ['R1-01A-admission', 'R1-01A-handoff']:
    base = SPEC / 'review-archives' / package
    manifest = json.loads((base / 'manifest.json').read_bytes())
    for entry in manifest['files']:
        actual = hashlib.sha256((base / entry['path']).read_bytes()).hexdigest()
        checks.append({'package': package, 'path': entry['path'], 'status': 'pass' if actual == entry['sha256'] else 'fail', 'sha256': actual})
    with zipfile.ZipFile(base / 'original.zip') as archive:
        for member in archive.namelist():
            if member.endswith('/'):
                continue
            local = base / member
            if local.is_file():
                checks.append({'package': package, 'zip_member': member, 'status': 'pass' if archive.read(member) == local.read_bytes() else 'fail'})
a = SPEC / 'review-archives/R1-01A-admission/original.zip'
b = SPEC / 'review-archives/R1-01A-handoff/original-R1-01A-admission.zip'
checks.append({'check': 'handoff admission ZIP equals admission original', 'status': 'pass' if a.read_bytes() == b.read_bytes() else 'fail'})
fields = []
fks = []
for table in contract['tables']:
    for field in table['fields']:
        fields.append({'table': table['table'], 'table_origin': table['origin'], **field})
    for fk in table['foreign_keys']:
        fks.append({'table': table['table'], **fk})
report = {'source_commit': contract['source_commit'], 'source_blobs': blobs, 'table_count': len(contract['tables']), 'field_count': len(fields), 'integrity': checks, 'fields': fields, 'foreign_keys': fks, 'tables': contract['tables'], 'global_rules': contract['global_rules'], 'choices': contract['new_choices'], 'local_status': 'review_in_progress', 'runtime_status': 'not_run', 'audit_status': 'not_run'}
(OUT / 'field-inventory.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
lines = ['# A1 外键关系', '', '```mermaid', 'flowchart LR']
for fk in fks:
    lines.append(f"  {fk['table']} -->|{','.join(fk['columns'])}| {fk['target']}")
lines += ['```', '', '关系环通过先建表、后添加外键处理；不关闭引用完整性。', '跨行归属、挑战证明链与锁顺序仍需事务守卫和真实 PostgreSQL 验收。']
(OUT / 'foreign-keys.md').write_text('\n'.join(lines) + '\n')
print(json.dumps({'tables': len(contract['tables']), 'fields': len(fields), 'foreign_keys': len(fks), 'integrity_failures': [x for x in checks if x['status'] != 'pass']}, ensure_ascii=False))
