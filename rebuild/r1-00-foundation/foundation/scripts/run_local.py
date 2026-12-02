"""Reproducible local probe runner. A pass is limited to the observed test scope."""
from pathlib import Path
import ast
import hashlib
import importlib.metadata as md
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / 'evidence'


def main():
    EVIDENCE.mkdir(exist_ok=True)
    result = {'scope': 'R1-00 synthetic local foundation only', 'remote_baseline': '6bcca995ad06fbd6ce70957b9f18da62e758d63f',
              'status': 'not_run', 'steps': [], 'production_business_tests': 0, 'remote_ci': 'not_run',
              'database_acceptance': 'not_run', 'python_venv': 'temporary venv without system-site-packages; offline copy of observed locked distributions; wheel hashes not verified'}
    logs = []
    def record(name, passed, **details):
        result['steps'].append({'id': name, 'status': 'pass' if passed else 'fail', **details})
    with tempfile.TemporaryDirectory(prefix='yanshi-r100-local-') as td:
        t = Path(td); home = t / 'home'; home.mkdir()
        env = {'PATH': os.environ['PATH'], 'HOME': str(home), 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
               'PYTHONNOUSERSITE': '1', 'PYTHONDONTWRITEBYTECODE': '1', 'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1',
               'PYTHONHASHSEED': '0', 'TZ': 'UTC', 'NO_COLOR': '1'}
        def cmd(name, argv, expected=0, **kw):
            started = time.monotonic()
            try:
                p = subprocess.run([str(x) for x in argv], cwd=ROOT, env=env, capture_output=True, text=True,
                                   timeout=kw.get('timeout', 90))
                good = p.returncode == expected
                logs.append(f'[{name}] $ '+ ' '.join(map(str, argv)) + '\n' + p.stdout + p.stderr + f'\nexit={p.returncode}, expected={expected}\n')
                record(name, good, exit_code=p.returncode, expected=expected, elapsed_ms=round((time.monotonic()-started)*1000))
                return p
            except (OSError, subprocess.TimeoutExpired) as e:
                record(name, False, error=type(e).__name__)
                return None
        venv = t / 'venv'; p = cmd('PY-VENV', [sys.executable, '-m', 'venv', '--without-pip', venv])
        py = venv / ('Scripts/python.exe' if os.name=='nt' else 'bin/python')
        if p and p.returncode==0:
            cp=cmd('PY-COPY-OBSERVED',[sys.executable,'foundation/scripts/materialize_observed_dependencies.py',venv])
            if cp and cp.returncode==0: result['offline_dependency_copy']=json.loads(cp.stdout)
            lock = json.loads((ROOT/'foundation/contracts/toolchain-lock.candidate.json').read_text())
            source = """import importlib.metadata as m,json,sys; d=json.load(open('foundation/contracts/toolchain-lock.candidate.json')); a={n:m.version(n) for n in d['python_probe_dependencies']}; assert a==d['python_probe_dependencies']; from packaging.specifiers import SpecifierSet; assert all(SpecifierSet(x['constraint']).contains(a[x['to']],prereleases=True) for x in d['python_probe_edges']); print(json.dumps({'packages':len(a),'constraints':len(d['python_probe_edges']),'isolated_prefix':sys.prefix!=sys.base_prefix,'reuses_system_site_packages':False}))"""
            q = cmd('PY-LOCK', [py,'-c',source]);
            if q and q.returncode==0: result['python_dependency_evidence']=json.loads(q.stdout)
            ast_source = "import ast,pathlib; files=list(pathlib.Path('foundation').rglob('*.py')); [ast.parse(p.read_text(encoding='utf-8'),filename=str(p)) for p in files]; print('parsed',len(files),'Python sources')"
            cmd('PY-AST', [py,'-c',ast_source])
            q = cmd('PYTEST', [py,'-m','pytest','-q','-p','no:cacheprovider','foundation/tests'])
            if q and q.returncode==0:
                m=re.search(r'(\d+) passed',q.stdout)
                if m: result['pytest_passed']=int(m.group(1))
            q = cmd('CODEGEN-DENY', [py,'foundation/scripts/codegen_gate.py'],expected=2)
            if q and q.returncode==2:
                j=json.loads(q.stdout); result['codegen_evidence']=j
                record('CODEGEN-DENY-SEMANTIC',j['allowed'] is False and j['new_codegen_files']==0 and j['source_volumes']==7)
            q = cmd('PG-PREREQUISITE', [py,'foundation/postgres/run_pg_probe.py','--evidence',str(EVIDENCE/'pg-probe.results.json')], expected=2)
            if q and q.returncode==2:
                j=json.loads(q.stdout); result['postgres_prerequisite']=j
                record('PG-FAIL-CLOSED',j['status']=='blocked' and j['checks']==[])
        else: record('PYTHON-PROBES',False,reason='virtual environment unavailable')
        tsc=shutil.which('tsc'); node=shutil.which('node')
        if tsc and node:
            q=cmd('TS-VERSION',[tsc,'--version']);
            if q and q.returncode==0: record('TS-LOCK',q.stdout.strip().split()[-1]==lock['typescript'] if 'lock' in locals() else False)
            q=cmd('NODE-VERSION',[node,'--version']);
            if q and q.returncode==0: record('NODE-LOCK',q.stdout.strip()==lock['node'] if 'lock' in locals() else False)
            cmd('TS-STRICT',[tsc,'--project','foundation/frontend/tsconfig.json','--noEmit','--pretty','false'])
            dest=t/'js'; q=cmd('TS-COMPILE',[tsc,'--project','foundation/frontend/tsconfig.json','--outDir',dest,'--pretty','false'])
            if q and q.returncode==0:
                q=cmd('TS-RUNTIME',[node,dest/'probe-contract.js']);
                if q and q.returncode==0: result['typescript_runtime_evidence']=json.loads(q.stdout)
        else: record('TYPESCRIPT-PROBES',False,reason='node or tsc unavailable')
        # Static file scan: narrow credential formats, not a comprehensive secret audit.
        patterns=[r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',r'gh[pousr]_[A-Za-z0-9]{30,}',r'sk-[A-Za-z0-9]{24,}']
        checked=0; hits=[]
        for path in sorted((ROOT/'foundation').rglob('*')):
            if not path.is_file() or path==Path(__file__) or '__pycache__' in path.parts: continue
            try: content=path.read_text(encoding='utf-8')
            except UnicodeDecodeError: continue
            checked+=1
            if any(re.search(pat,content) for pat in patterns): hits.append(str(path.relative_to(ROOT)))
        record('NARROW-SECRET-SCAN',not hits,files_checked=checked,matched_files=hits,limits='three patterns; not exhaustive')
        policy=json.loads((ROOT/'foundation/contracts/environment-policy.json').read_text())
        record('SYNTHETIC-POLICY',policy['mode']=='synthetic' and all(policy[k] is False for k in ('production_connections','external_ai','external_payment','external_auth_channels','formal_business_tables','formal_api_codegen','production_migration')))
        # This checks the Compose declaration, not actual containers.
        compose=(ROOT/'foundation/postgres/compose.probe.yml').read_text()
        record('COMPOSE-STATIC-BOUNDARY',compose.count('network_mode: none')==2 and compose.count('pull_policy: never')==2 and not re.search(r'^\s*(?:ports|privileged|volumes):',compose,re.M),limits='text-level check only; no Docker runtime')
    result['status']='pass' if all(x['status']=='pass' for x in result['steps']) else 'fail'
    result['local_checks_passed']=sum(x['status']=='pass' for x in result['steps']); result['local_checks_total']=len(result['steps'])
    log='\n'.join(logs); (EVIDENCE/'local-test.log').write_text(log,encoding='utf-8')
    result['log_sha256']=hashlib.sha256(log.encode()).hexdigest()
    (EVIDENCE/'local-validation.results.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return 0 if result['status']=='pass' else 1

if __name__=='__main__': raise SystemExit(main())
