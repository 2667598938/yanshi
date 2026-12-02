import hashlib,json,os,pathlib,re,secrets,shutil,subprocess,sys,tempfile,time
R=pathlib.Path(__file__).resolve().parents[1]; E=R/'closeout-evidence';E.mkdir(exist_ok=True)
which=sys.argv[1]; out={'status':'fail','scope':'synthetic-only','checks':[]}
images=json.loads((R/'ci-validation/versions.json').read_text())
image=images['postgres']['image'] if which=='worker' else 'dxflrs/garage@sha256:850490b7aef237f30859c7deeae8a7c99121cccbdf13dc57d6d10ae6e3e3694d'
name='r100-closeout-'+which+'-'+secrets.token_hex(5)
with tempfile.TemporaryDirectory(prefix=name) as td:
    p=pathlib.Path(td); home=p/'home';home.mkdir(); cfg=p/'docker';cfg.mkdir()
    env={'PATH':os.environ['PATH'],'HOME':str(home),'DOCKER_CONFIG':str(cfg),'LANG':'C.UTF-8','TZ':'UTC'}
    def call(args,check=True,timeout=40,extra=None):
        r=subprocess.run([str(x) for x in args],env=env if extra is None else dict(env,**extra),capture_output=True,text=True,timeout=timeout)
        if check and r.returncode: raise RuntimeError(str(args[0])+' exit '+str(r.returncode))
        return r
    def d(*args,check=True,timeout=40): return call(['docker',*args],check,timeout)
    def record(id,**x):out['checks'].append({'id':id,'status':'pass',**x})
    def cli(*args,check=True):return d('exec',name,'/garage',*args,check=check)
    def sql(q,check=True):return d('exec',name,'psql','-U','probe','-d','probe','-At','-v','ON_ERROR_STOP=1','-c',q,check=check)
    def retry(f):
        for i in range(40):
            r=f()
            if r.returncode==0: return r.stdout
            time.sleep(0.5)
        raise RuntimeError('readiness timeout')
    def inspect():
        info=json.loads(d('inspect',name).stdout)[0]; h=info['HostConfig']
        assert h['NetworkMode']=='none' and not h['PortBindings'] and h['Memory']==512*1024*1024 and h['NanoCpus']==10**9 and h['PidsLimit']==128
        pid=info['State']['Pid']; assert pid>0
        cgroup=pathlib.Path('/proc')/str(pid)/'cgroup'
        cg=next(x.split(':',2)[2] for x in cgroup.read_text().splitlines() if x.startswith('0::'))
        path=pathlib.Path('/sys/fs/cgroup')/cg.lstrip('/')
        vals={k:(path/k).read_text().strip() for k in ['memory.max','cpu.max','pids.max']}
        assert vals['memory.max']==str(512*1024*1024) and vals['pids.max']=='128'
        a,b=map(int,vals['cpu.max'].split());assert a==b
        net=call(['sudo','-n','nsenter','-t',str(pid),'-n','ip','-o','link','show']).stdout
        assert len(net.strip().splitlines())==1 and 'lo:' in net
        assert not call(['sudo','-n','nsenter','-t',str(pid),'-n','ip','route','show']).stdout.strip()
        record('actual-cgroup-and-network',limits=vals,network='none',ports=0)
        return pid
    try:
        d('pull','--platform','linux/amd64',image,timeout=150)
        im=json.loads(d('image','inspect',image).stdout)[0];assert im['Os']=='linux' and im['Architecture']=='amd64' and any(x.split('@')[-1]==image.split('@')[-1] for x in im['RepoDigests'])
        out['image']=image
        common=['run','-d','--name',name,'--network','none','--memory','512m','--cpus','1','--pids-limit','128','--security-opt','no-new-privileges','--read-only','--tmpfs','/tmp:rw,size=256m']
        if which=='worker':
            d(*common,'--tmpfs','/var/lib/postgresql/data:rw,size=128m','--tmpfs','/var/run/postgresql:rw,size=16m','-e','POSTGRES_USER=probe','-e','POSTGRES_DB=probe','-e','POSTGRES_HOST_AUTH_METHOD=trust',image)
            retry(lambda:sql('SELECT 1',False)); inspect()
            sql("CREATE TABLE q(id integer primary key, state text not null); CREATE TABLE effects(id integer primary key); INSERT INTO q VALUES(1,'pending'),(2,'pending');")
            # Actual second client kills a blocked worker backend before commit.
            cmd=['docker','exec',name,'psql','-U','probe','-d','probe','-At','-v','ON_ERROR_STOP=1','-c',"BEGIN; SET LOCAL application_name='r100_fault'; INSERT INTO effects VALUES(1); UPDATE q SET state='done' WHERE id=1; SELECT pg_sleep(30); COMMIT;"]
            worker=subprocess.Popen(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                for i in range(40):
                    if sql("SELECT count(*) FROM pg_stat_activity WHERE application_name='r100_fault' AND wait_event='PgSleep'").stdout.strip()=='1': break
                    time.sleep(.2)
                else: raise RuntimeError('worker did not reach fault barrier')
                assert sql("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name='r100_fault'").stdout.strip()=='t'
                worker.communicate(timeout=10);assert worker.returncode!=0
                assert sql("SELECT state||':'||(SELECT count(*) FROM effects) FROM q WHERE id=1").stdout.strip()=='pending:0'
                record('worker-crash-before-commit',exit=worker.returncode,rollback=True)
            finally:
                if worker.poll() is None: worker.kill();worker.communicate()
            for _ in range(2):
                sql("BEGIN; INSERT INTO effects VALUES(1) ON CONFLICT DO NOTHING; UPDATE q SET state='done' WHERE id=1; COMMIT;")
            assert sql("SELECT state||':'||(SELECT count(*) FROM effects) FROM q WHERE id=1").stdout.strip()=='done:1'
            record('worker-replay-after-commit',effects=1)
            assert sql("SELECT state FROM q WHERE id=2").stdout.strip()=='pending';record('unrelated-task-unchanged')
            out['scope']='real PG independent worker client, termination and idempotent synthetic transaction; not production broker or lease implementation'
        else:
            conf=p/'garage.toml';conf.write_text('metadata_dir = "/tmp/meta"\ndata_dir = "/tmp/data"\ndb_engine = "sqlite"\nreplication_factor = 1\nrpc_bind_addr = "127.0.0.1:3901"\nrpc_public_addr = "127.0.0.1:3901"\nrpc_secret = "'+secrets.token_hex(32)+'"\n[s3_api]\ns3_region = "garage"\napi_bind_addr = "127.0.0.1:3900"\nroot_domain = ".s3.garage.localhost"\n')
            conf.chmod(0o644)
            d(*common,'--cap-drop','ALL','-v',str(conf)+':/etc/garage.toml:ro','--entrypoint','/garage',image,'server')
            status=retry(lambda:cli('status',check=False));pid=inspect()
            node=re.search(r'(?m)^\s*([0-9a-f]{16,64})\s',status)
            assert node
            cli('layout','assign','-z','probe','-c','1G',node.group(1));cli('layout','apply','--version','1')
            for bucket in ('synthetic-files','synthetic-other'):cli('bucket','create',bucket)
            keyout=cli('key','create','probe-key').stdout
            key=re.search(r'Key ID:\s*(GK[0-9a-fA-F]+)',keyout).group(1);secret=re.search(r'Secret key:\s*([0-9a-fA-F]+)',keyout).group(1)
            cli('bucket','allow','--read','--write','--owner','synthetic-files','--key','probe-key')
            aws=shutil.which('aws');assert aws
            out['aws_cli']=call([aws,'--version']).stdout.strip() or 'version reported on stderr'
            ae={'PATH':env['PATH'],'HOME':str(home),'AWS_ACCESS_KEY_ID':key,'AWS_SECRET_ACCESS_KEY':secret,'AWS_DEFAULT_REGION':'garage','AWS_EC2_METADATA_DISABLED':'true','AWS_MAX_ATTEMPTS':'1','AWS_CONFIG_FILE':os.devnull,'AWS_SHARED_CREDENTIALS_FILE':os.devnull,'AWS_PAGER':''}
            def s3(*args,check=True):
                return call(['sudo','-n','nsenter','-t',str(pid),'-n','setpriv','--reuid',str(os.getuid()),'--regid',str(os.getgid()),'--clear-groups','env','-i',*[k+'='+v for k,v in ae.items()],aws,'--no-cli-pager','--endpoint-url','http://127.0.0.1:3900',*args],check=check,timeout=30)
            payload=p/'payload';payload.write_bytes(b'R1-00 SYNTHETIC attachment\n'); received=p/'received'
            s3('s3api','put-object','--bucket','synthetic-files','--key','staging/a','--body',payload)
            s3('s3api','get-object','--bucket','synthetic-files','--key','staging/a',received)
            assert received.read_bytes()==payload.read_bytes();record('object-put-get',sha256=hashlib.sha256(received.read_bytes()).hexdigest())
            assert s3('--no-sign-request','s3api','get-object','--bucket','synthetic-files','--key','staging/a',p/'anon',check=False).returncode!=0
            assert s3('s3api','put-object','--bucket','synthetic-other','--key','a','--body',payload,check=False).returncode!=0
            record('anonymous-and-cross-bucket-denied')
            s3('s3api','copy-object','--bucket','synthetic-files','--copy-source','synthetic-files/staging/a','--key','ready/a')
            s3('s3api','delete-object','--bucket','synthetic-files','--key','staging/a')
            assert s3('s3api','head-object','--bucket','synthetic-files','--key','staging/a',check=False).returncode!=0
            s3('s3api','get-object','--bucket','synthetic-files','--key','ready/a',p/'ready')
            assert (p/'ready').read_bytes()==payload.read_bytes()
            record('synthetic-stage-promote-delete',note='storage primitives only; no real antivirus or application authorization')
            s3('s3api','delete-object','--bucket','synthetic-files','--key','ready/a')
            assert s3('s3api','head-object','--bucket','synthetic-files','--key','ready/a',check=False).returncode!=0
            record('object-delete')
            cli('bucket','deny','--read','--write','--owner','synthetic-files','--key','probe-key')
            assert s3('s3api','put-object','--bucket','synthetic-files','--key','after-revoke','--body',payload,check=False).returncode!=0
            record('revoked-key-denied')
        out['status']='pass'
    except Exception as ex:
        out['error']=type(ex).__name__+': '+str(ex)[:250]
        # Never print raw service or credential logs.
    finally:
        out['cleanup_exit']=d('rm','-f',name,check=False).returncode
        if out['cleanup_exit']!=0:out['status']='fail'
        (E/(which+'.results.json')).write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
    raise SystemExit(0 if out['status']=='pass' else 1)
