"""Run original probe in temporary copy with only additional cgroup resource limits."""
import hashlib,json,os,pathlib,shutil,subprocess,sys,tempfile
root=pathlib.Path(__file__).resolve().parents[1]
v=json.loads((root/'ci-validation/versions.json').read_text())
evidence=root/'ci-evidence'; evidence.mkdir(exist_ok=True)
r={'status':'blocked','scope':'synthetic-only','image_versions':{},'original_probe_unchanged':True}
def save():
    (evidence/'database-preflight.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
with tempfile.TemporaryDirectory(prefix='r100-ci-') as td:
    p=pathlib.Path(td); home=p/'home';home.mkdir(); dockerconfig=p/'docker-config';dockerconfig.mkdir()
    env={'PATH':os.environ['PATH'],'HOME':str(home),'DOCKER_CONFIG':str(dockerconfig),'LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC','PYTHONNOUSERSITE':'1','R1_PG_IMAGE':v['postgres']['image'],'R1_REDIS_IMAGE':v['redis']['image']}
    def run(*args,timeout=90):
        return subprocess.run(args,env=env,capture_output=True,text=True,check=True,timeout=timeout)
    try:
        assert shutil.which('docker') and sys.flags.optimize==0
        r['docker_version']=run('docker','--version').stdout.strip();r['compose_version']=run('docker','compose','version').stdout.strip()
        for k,executable,verkey in [('postgres','postgres','PG_VERSION'),('redis','redis-server','REDIS_VERSION')]:
            im=v[k]['image'];run('docker','pull','--platform','linux/amd64',im,timeout=150)
            info=json.loads(run('docker','image','inspect',im).stdout)[0]
            assert info['Os']=='linux' and info['Architecture']=='amd64'
            assert any(x.split('@')[-1]==im.split('@')[-1] for x in info['RepoDigests'])
            declared=dict(x.split('=',1) for x in info['Config']['Env'] if '=' in x).get(verkey,'')
            assert declared.split('-')[0]==v[k]['version'], (k,declared)
            out=run('docker','run','--rm','--network','none','--read-only','--cpus','1','--memory','128m','--pids-limit','32','--entrypoint',executable,im,'--version',timeout=30).stdout.strip()
            assert v[k]['version'] in out
            r['image_versions'][k]={'digest':im,'reported':out,'platform':'linux/amd64'}
        copied=p/'original';shutil.copytree(root/'foundation',copied/'foundation')
        compose=copied/'foundation/postgres/compose.probe.yml';s=compose.read_text();r['original_compose_sha256']=hashlib.sha256(compose.read_bytes()).hexdigest()
        for svc,mem in [('pg','512m'),('redis','128m')]:
            old='  '+svc+':\n';assert s.count(old)==1
            s=s.replace(old,old+'    mem_limit: '+mem+'\n    cpus: 1.0\n    pids_limit: 128\n')
        compose.write_text(s);r['bounded_compose_sha256']=hashlib.sha256(compose.read_bytes()).hexdigest()
        r['status']='ready';save()
        cmd=[sys.executable,str(copied/'foundation/postgres/run_pg_probe.py'),'--execute','--evidence',str(evidence/'pg-probe-ci.results.json')]
        proc=subprocess.run(cmd,env=env,timeout=300)
        r['probe_exit']=proc.returncode;r['status']='pass' if proc.returncode==0 else 'fail';save();raise SystemExit(proc.returncode)
    except (Exception,KeyboardInterrupt) as ex:
        r['status']='fail';r['error']=type(ex).__name__;save();raise SystemExit(1)
