"""Opt-in disposable PostgreSQL/Redis probe. No external DSN or automatic pulls.
This script is for isolated test fixtures only. Run from a local Docker context.
A missing prerequisite exits 2 and must not be recorded as a passed PG test.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DB = 'yanshi_r1_probe'
ROLE = 'r1probe'
RESTORE = 'yanshi_r1_restore'
DIGEST = re.compile(r'(?:docker\.io/)?(?:library/)?(?:postgres|redis)@sha256:[a-f0-9]{64}\Z')


def prerequisite():
    if shutil.which('docker') is None:
        return 'DOCKER_NOT_INSTALLED'
    if os.environ.get('DOCKER_HOST') and not os.environ['DOCKER_HOST'].startswith(('unix://', 'npipe://')):
        return 'NONLOCAL_DOCKER_HOST'
    for key, image in [('R1_PG_IMAGE', 'postgres'), ('R1_REDIS_IMAGE', 'redis')]:
        value = os.environ.get(key, '')
        if not DIGEST.fullmatch(value) or value.split('@')[0].split('/')[-1] != image:
            return f'{key}_APPROVED_DIGEST_REQUIRED'
    return None


def run(cmd, *, data=None, timeout=40, env=None, binary=False, ok=True):
    p = subprocess.run(cmd, input=data, capture_output=True, text=not binary, timeout=timeout, env=env)
    if ok and p.returncode:
        # Do not dump process environment or potentially sensitive arbitrary stderr.
        raise RuntimeError(f'COMMAND_EXIT_{p.returncode}')
    return p


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true', help='explicitly opt into a fresh local synthetic Compose project')
    parser.add_argument('--evidence', type=Path, default=ROOT / 'evidence' / 'pg-probe.results.json')
    args = parser.parse_args()
    results = {'scope': 'synthetic-only', 'database': DB, 'status': 'blocked', 'checks': [],
               'production_migration': False, 'remote_write': False}
    def write():
        args.evidence.parent.mkdir(parents=True, exist_ok=True)
        args.evidence.write_text(json.dumps(results, indent=2, ensure_ascii=False) + '\n')
        print(json.dumps(results, ensure_ascii=False))
    reason = 'PYTHON_OPTIMIZATION_NOT_ALLOWED' if not __debug__ else prerequisite()
    if reason or not args.execute:
        results['reason'] = reason or 'EXPLICIT_EXECUTE_REQUIRED'
        write()
        return 2
    # Reject remote Docker contexts. Images must already be local; no pulls allowed.
    context = run(['docker', 'context', 'show']).stdout.strip()
    endpoint = run(['docker', 'context', 'inspect', context, '--format', '{{.Endpoints.docker.Host}}']).stdout.strip()
    if not endpoint.startswith(('unix://', 'npipe://')):
        results['reason'] = 'NONLOCAL_DOCKER_CONTEXT'; write(); return 2
    for k in ('R1_PG_IMAGE', 'R1_REDIS_IMAGE'):
        img = os.environ[k]
        info = json.loads(run(['docker', '--context', context, 'image', 'inspect', img]).stdout)[0]
        if not any(x.split('@')[-1] == img.split('@')[-1] for x in info.get('RepoDigests', [])):
            results['reason'] = 'IMAGE_DIGEST_NOT_LOCAL'; write(); return 2
    project = 'yanshi-r100-' + secrets.token_hex(6)
    results['project'] = project
    with tempfile.TemporaryDirectory(prefix='yanshi-r100-') as td:
        sp = Path(td) / 'pg-secret'; sp.write_text(secrets.token_hex(24)); sp.chmod(0o444)
        empty_env = Path(td) / 'empty.env'; empty_env.write_text('')
        env = dict(os.environ, R1_PG_SECRET_FILE=str(sp))
        # Explicit compose file and unique project; no inherited compose project name.
        compose = ['docker', '--context', context, 'compose', '--env-file', str(empty_env), '-p', project, '-f', str(HERE / 'compose.probe.yml')]
        proc_a = None
        def dc(*a, **kw):
            return run(compose + list(a), env=env, **kw)
        def psql_cmd(db=DB, app='r100_ctl'):
            if db not in (DB, RESTORE): raise ValueError('unexpected db')
            return compose + ['exec', '-T', '-e', 'PGAPPNAME=' + app, 'pg', 'psql', '-XqAt', '-v', 'ON_ERROR_STOP=1', '-v', 'VERBOSITY=verbose', '-U', ROLE, '-d', db]
        def sql(q, db=DB, app='r100_ctl', ok=True):
            return run(psql_cmd(db, app), data=q, env=env, ok=ok)
        def expect(q, expected, db=DB):
            actual = sql(q, db).stdout.strip()
            if actual != expected: raise AssertionError(f'EXPECTED_{expected}_GOT_{actual}')
            return actual
        def checked(name, **kwargs):
            results['checks'].append({'id': name, 'status': 'pass', **kwargs})
        try:
            dc('up', '-d', '--wait', '--wait-timeout', '90', '--pull', 'never', timeout=110)
            # Real environment guard: confirm containers belong to unique project and have no networking or ports.
            for svc in ('pg', 'redis'):
                cid = dc('ps', '-q', svc).stdout.strip()
                info = json.loads(run(['docker', '--context', context, 'inspect', cid]).stdout)[0]
                hc = info['HostConfig']; labels = info['Config']['Labels']
                assert labels['com.docker.compose.project'] == project
                assert hc['NetworkMode'] == 'none' and not hc.get('PortBindings')
            checked('PG-ENV', network='none', ports=0)
            results['postgres_version'] = sql('SHOW server_version;').stdout.strip()
            sql((HERE / 'fixture.sql').read_text())
            expect('SELECT rev FROM r1_probe.guard_counter WHERE id=1;', '0')
            # Transaction rollback and atomic receipt/outbox: failed synthetic unit must leave neither row.
            sql("BEGIN; UPDATE r1_probe.guard_counter SET rev=1; INSERT INTO r1_probe.receipt_probe VALUES ('rollback',1); INSERT INTO r1_probe.outbox_probe VALUES ('rollback','fixture'); ROLLBACK;")
            expect("SELECT (SELECT rev FROM r1_probe.guard_counter WHERE id=1)||':'||(SELECT count(*) FROM r1_probe.receipt_probe)||':'||(SELECT count(*) FROM r1_probe.outbox_probe);", '0:0:0')
            checked('PG-ROLLBACK', final='0:0:0')
            sql("BEGIN; INSERT INTO r1_probe.receipt_probe VALUES ('commit',1); INSERT INTO r1_probe.outbox_probe VALUES ('commit','fixture'); COMMIT;")
            expect('SELECT count(*) FROM r1_probe.receipt_probe r JOIN r1_probe.outbox_probe o USING(probe_key);', '1')
            checked('PG-ATOMIC-COMMIT', joined_rows=1)
            dup = sql("INSERT INTO r1_probe.receipt_probe VALUES ('commit',2);", ok=False)
            assert dup.returncode != 0 and '23505' in dup.stderr
            expect("SELECT value FROM r1_probe.receipt_probe WHERE probe_key='commit';", '1')
            checked('PG-UNIQUE', sqlstate='23505')
            # Failure injection: duplicate outbox PK after new receipt write -> both must roll back.
            inj = sql("BEGIN; INSERT INTO r1_probe.receipt_probe VALUES ('inject',3); INSERT INTO r1_probe.outbox_probe VALUES ('commit','duplicate'); COMMIT;", ok=False)
            assert inj.returncode != 0 and '23505' in inj.stderr
            expect("SELECT count(*) FROM r1_probe.receipt_probe WHERE probe_key='inject';", '0')
            checked('PG-FAULT-ROLLBACK', sqlstate='23505', residual_rows=0)
            # Two independent server connections. Use pg_blocking_pids, not a sleep-only assertion.
            proc_a = subprocess.Popen(psql_cmd(app='r100_a'), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True, bufsize=1, env=env)
            q = queue.Queue()
            def read_a():
                for line in proc_a.stdout: q.put(line.strip())
                q.put(None)
            th = threading.Thread(target=read_a, daemon=True); th.start()
            proc_a.stdin.write("BEGIN; SET LOCAL lock_timeout='20s'; SELECT pg_backend_pid(); SELECT rev FROM r1_probe.guard_counter WHERE id=1 FOR UPDATE;\n\\echo LOCKED\n"); proc_a.stdin.flush()
            pid_a = q.get(timeout=15); rev_a = q.get(timeout=15); marker = q.get(timeout=15)
            assert pid_a and pid_a.isdigit() and rev_a == '0' and marker == 'LOCKED'
            with ThreadPoolExecutor(max_workers=1) as pool:
                future_b = pool.submit(sql, "SET lock_timeout='20s'; SELECT pg_backend_pid(); WITH changed AS (UPDATE r1_probe.guard_counter SET rev=rev+1,payload='b' WHERE id=1 AND rev=0 RETURNING rev) SELECT count(*) FROM changed;", DB, 'r100_b')
                try:
                    until = time.monotonic() + 10; observed = False
                    while time.monotonic() < until:
                        blocked = sql("SELECT count(*) FROM pg_stat_activity WHERE application_name='r100_b' AND cardinality(pg_blocking_pids(pid))>0;").stdout.strip()
                        if blocked == '1': observed = True; break
                        time.sleep(0.1)
                    assert observed, 'no server-side blocking evidence'
                    proc_a.stdin.write("UPDATE r1_probe.guard_counter SET rev=rev+1,payload='a' WHERE id=1 AND rev=0; COMMIT;\n\\echo COMMITTED\n\\q\n"); proc_a.stdin.flush()
                    assert q.get(timeout=10) == 'COMMITTED'
                    assert proc_a.wait(timeout=10) == 0
                    b = future_b.result(timeout=25).stdout.strip().splitlines()
                    assert len(b) == 2 and b[0].isdigit() and b[0] != pid_a and b[1] == '0'
                    expect("SELECT rev||':'||payload FROM r1_probe.guard_counter WHERE id=1;", '1:a')
                    checked('PG-LOCK-CAS', distinct_backends=True, server_blocking_observed=True, stale_cas_rows=0, final='1:a')
                finally:
                    if proc_a.poll() is None: proc_a.terminate(); proc_a.wait(timeout=5)
            # Genuine logical backup and restore inside the same disposable isolated cluster.
            dump = dc('exec','-T','pg','pg_dump','-U',ROLE,'-d',DB,'-Fc','--schema=r1_probe',binary=True).stdout
            assert dump.startswith(b'PGDMP') and len(dump)>0
            dc('exec','-T','pg','createdb','-U',ROLE,RESTORE)
            dc('exec','-T','pg','pg_restore','--exit-on-error','-U',ROLE,'-d',RESTORE,binary=True,data=dump)
            row_query = "SELECT json_build_object('guard',(SELECT json_agg(t ORDER BY id) FROM r1_probe.guard_counter t),'receipt',(SELECT json_agg(t ORDER BY probe_key) FROM r1_probe.receipt_probe t),'outbox',(SELECT json_agg(t ORDER BY probe_key) FROM r1_probe.outbox_probe t));"
            source_rows = sql(row_query).stdout.strip(); restored_rows = sql(row_query, RESTORE).stdout.strip()
            assert json.loads(source_rows) == json.loads(restored_rows)
            constraints = "SELECT count(*) FROM pg_constraint WHERE connamespace='r1_probe'::regnamespace;"
            original_constraints = sql(constraints).stdout.strip(); assert int(original_constraints)>0
            expect(constraints, original_constraints, RESTORE)
            dup2 = sql("INSERT INTO r1_probe.receipt_probe VALUES ('commit',2);",RESTORE,ok=False)
            assert dup2.returncode != 0 and '23505' in dup2.stderr
            checked('PG-BACKUP-RESTORE', dump_bytes=len(dump), dump_sha256=hashlib.sha256(dump).hexdigest(),
                    restored_rows_match=True, constraints_match=True, unique_constraint_enforced=True)
            assert dc('exec','-T','redis','redis-cli','PING').stdout.strip() == 'PONG'
            assert dc('exec','-T','redis','redis-cli','SET','r100:fixture','synthetic').stdout.strip() == 'OK'
            assert dc('exec','-T','redis','redis-cli','GET','r100:fixture').stdout.strip() == 'synthetic'
            checked('REDIS-PROBE', ping='PONG', value_roundtrip=True)
            results['status'] = 'pass'
        except Exception as e:
            results['status'] = 'fail'; results['reason'] = type(e).__name__
        finally:
            if proc_a is not None and proc_a.poll() is None: proc_a.terminate(); proc_a.wait(timeout=5)
            try:
                cleanup = dc('down','--volumes','--remove-orphans',timeout=60,ok=False)
                results['cleanup_exit'] = cleanup.returncode
                if cleanup.returncode: results['status'] = 'fail'
            except Exception: results['status']='fail'; results['cleanup_exit']='unknown'
    write()
    return 0 if results['status'] == 'pass' else 1


if __name__ == '__main__':
    raise SystemExit(main())
