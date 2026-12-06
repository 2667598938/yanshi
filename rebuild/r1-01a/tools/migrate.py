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
 up=(ROOT/'migrations/001.up.sql').read_text(); down=(ROOT/'migrations/001.down.sql').read_text()
 digest=hashlib.sha256(up.encode()).hexdigest()
 bootstrap="""BEGIN;
SELECT pg_advisory_xact_lock(173628901);
CREATE SCHEMA IF NOT EXISTS yanshi_migrations;
CREATE TABLE IF NOT EXISTS yanshi_migrations.versions(version integer PRIMARY KEY, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now());
"""
 if direction=='up':
  body=up.removeprefix('BEGIN;').rsplit('COMMIT;',1)[0]
  sql=bootstrap+f"""DO $migration$ BEGIN
IF EXISTS(SELECT FROM yanshi_migrations.versions WHERE version=1 AND sha256<>'{digest}') THEN
 RAISE EXCEPTION 'Migration checksum mismatch';
END IF;
IF NOT EXISTS(SELECT FROM yanshi_migrations.versions WHERE version=1) THEN
{body}
INSERT INTO yanshi_migrations.versions(version,sha256) VALUES(1,'{digest}');
END IF;
END $migration$;
COMMIT;
"""
 else:
  body=down.removeprefix('BEGIN;').rsplit('COMMIT;',1)[0]
  sql=bootstrap+f"""DO $migration$ BEGIN
IF EXISTS(SELECT FROM yanshi_migrations.versions WHERE version=1) THEN
 IF NOT EXISTS(SELECT FROM yanshi_migrations.versions WHERE version=1 AND sha256='{digest}') THEN RAISE EXCEPTION 'Migration checksum mismatch'; END IF;
{body}
DELETE FROM yanshi_migrations.versions WHERE version=1;
END IF;
END $migration$;
COMMIT;
"""
 return execute(sql)
if __name__=='__main__':
 parser=argparse.ArgumentParser(); parser.add_argument('direction',choices=['up','down']); args=parser.parse_args()
 r=migrate(args.direction); print(r.stdout,end=''); print(r.stderr,end=''); raise SystemExit(r.returncode)
