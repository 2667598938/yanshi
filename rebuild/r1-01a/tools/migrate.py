"""Versioned local-only migration runner for the dedicated synthetic container."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DOCKER=['docker','--host=unix:///var/run/docker.sock']
CONTAINER='yanshi-a1-pg-local'
def execute(sql):
 meta=json.loads(subprocess.check_output(DOCKER+['inspect',CONTAINER]))[0]
 if meta['Config']['Labels'].get('yanshi.scope')!='synthetic-a1' or meta['HostConfig']['NetworkMode']!='none':
  raise RuntimeError('Dedicated isolated synthetic container required')
 result=subprocess.run(DOCKER+['exec','-i',CONTAINER,'psql','-X','-v','ON_ERROR_STOP=1','-U','yanshi_a1','-d','yanshi_a1_synthetic'],input=sql,text=True,capture_output=True)
 return result

def migrate(direction):
    versions = (1, 2) if direction == 'up' else (2, 1)
    chunks = ["""BEGIN;
SELECT pg_advisory_xact_lock(173628901);
CREATE SCHEMA IF NOT EXISTS yanshi_migrations;
CREATE TABLE IF NOT EXISTS yanshi_migrations.versions (
    version integer PRIMARY KEY, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now()
);"""]
    for version in versions:
        prefix = ROOT / 'migrations' / f'{version:03d}'
        up = prefix.with_suffix('.up.sql').read_text(encoding='utf-8').strip()
        script = up if direction == 'up' else prefix.with_suffix('.down.sql').read_text(encoding='utf-8').strip()
        if not script.startswith('BEGIN;') or not script.endswith('COMMIT;'):
            raise ValueError(f'Invalid migration boundary for version {version}')
        # Keep the original 001 digest (including its trailing newline).
        digest = hashlib.sha256(prefix.with_suffix('.up.sql').read_text(encoding='utf-8').encode()).hexdigest()
        body = script[len('BEGIN;'):-len('COMMIT;')]
        condition = 'NOT EXISTS' if direction == 'up' else 'EXISTS'
        record = (f"INSERT INTO yanshi_migrations.versions(version,sha256) VALUES ({version},'{digest}');"
                  if direction == 'up' else f'DELETE FROM yanshi_migrations.versions WHERE version={version};')
        chunks.append(f"""DO $migration$ BEGIN
            IF EXISTS (SELECT FROM yanshi_migrations.versions WHERE version={version} AND sha256<>'{digest}') THEN
                RAISE EXCEPTION 'Migration checksum mismatch for version {version}';
            END IF;
            IF {condition} (SELECT FROM yanshi_migrations.versions WHERE version={version}) THEN
                {body}
                {record}
            END IF;
        END $migration$;""")
    return execute('\n'.join([*chunks, 'COMMIT;']))

if __name__=='__main__':
 parser=argparse.ArgumentParser(); parser.add_argument('direction',choices=['up','down']); args=parser.parse_args()
 r=migrate(args.direction); print(r.stdout,end=''); print(r.stderr,end=''); raise SystemExit(r.returncode)
