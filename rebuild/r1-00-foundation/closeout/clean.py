import hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, urllib.request, zipfile, email.parser
R=pathlib.Path(__file__).resolve().parents[1]
E=R/'closeout-evidence'; E.mkdir(exist_ok=True)
def run(args,env,cwd=R,timeout=150):
    p=subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,text=True,timeout=timeout)
    if p.returncode: raise RuntimeError('command failed: '+str(args[0])+' exit='+str(p.returncode)+' '+p.stderr[-1600:])
    return p.stdout
def save(name,v): (E/name).write_text(json.dumps(v,indent=2)+'\n')
def isolated(args,env,cwd=R):
    prefix=['sudo','-n','unshare','--net','--setgid',str(os.getgid()),'--setuid',str(os.getuid()),'env','-i']
    return run(prefix+[k+'='+v for k,v in env.items()]+['timeout','150s',sys.executable,'-c',"import os,socket,sys; assert {n for _,n in socket.if_nameindex()}=={'lo'}; assert os.getuid()!=0; os.execvp(sys.argv[1],sys.argv[1:])"]+list(args),env,cwd)
with tempfile.TemporaryDirectory(prefix='r100-clean-') as tmp:
    p=pathlib.Path(tmp); home=p/'home'; home.mkdir()
    env={'PATH':os.environ['PATH'],'HOME':str(home),'LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC','PYTHONNOUSERSITE':'1','PIP_CONFIG_FILE':os.devnull,'NPM_CONFIG_USERCONFIG':os.devnull,'NPM_CONFIG_GLOBALCONFIG':str(p/'empty-global.npmrc'),'NPM_CONFIG_CACHE':str(p/'npm-cache'),'NPM_CONFIG_REGISTRY':'https://registry.npmjs.org','NODE_OPTIONS':'--max-old-space-size=512','CI':'true'}
    (p/'empty-global.npmrc').touch()
    which=sys.argv[1]
    if which=='python':
        lock=R/'closeout/python-linux-amd64-cp313.requirements.txt'
        req=dict(line.strip().split()[0].split('==') for line in lock.read_text().splitlines() if line.strip() and not line.startswith('#'))
        normal=lambda s: re.sub(r'[-_.]+','-',s).lower()
        wheels=p/'wheels'; wheels.mkdir()
        run([sys.executable,'-m','pip','--isolated','download','--index-url','https://pypi.org/simple','--only-binary=:all:','--no-cache-dir','--require-hashes','-r',lock,'-d',wheels],env)
        found={}
        for f in sorted(wheels.glob('*.whl')):
            name,version=f.name.split('-')[:2]; name=normal(name)
            assert req[name]==version and name not in found,(name,version)
            h=hashlib.sha256(f.read_bytes()).hexdigest()
            with urllib.request.urlopen('https://pypi.org/pypi/'+name+'/'+version+'/json',timeout=15) as response: metadata=json.load(response)
            assert any(x['filename']==f.name and x['digests']['sha256']==h for x in metadata['urls'])
            found[name]={'version':version,'file':f.name,'sha256':h,'license':metadata['info'].get('license_expression') or metadata['info'].get('license') or 'review_required'}
        assert set(found)==set(req), (set(req)-set(found),set(found)-set(req))
        for name,x in found.items():
            with zipfile.ZipFile(wheels/x['file']) as wz:
                metadata=next(n for n in wz.namelist() if n.endswith('.dist-info/METADATA'))
                msg=email.parser.BytesParser().parsebytes(wz.read(metadata))
                x['wheel_license_expression']=msg.get('License-Expression')
                x['wheel_license_classifiers']=[v for v in msg.get_all('Classifier',[]) if v.startswith('License ::')]
                x['notice_files']={n:hashlib.sha256(wz.read(n)).hexdigest() for n in wz.namelist() if '.dist-info/' in n and re.search(r'license|copying|notice',n,re.I) and not n.endswith('/')}

        hashed=E/'python-linux-amd64-cp313.requirements.txt'
        hashed.write_text(''.join(f"{name}=={x['version']} --hash=sha256:{x['sha256']}\n" for name,x in sorted(found.items())))
        assert hashed.read_bytes()==lock.read_bytes()
        run([sys.executable,'-m','venv',p/'venv'],env); py=str(p/'venv/bin/python')
        namespace=isolated([py,'-c',"import os,socket; assert {name for _,name in socket.if_nameindex()}=={'lo'}; print(os.readlink('/proc/self/ns/net'))"],env).strip()
        assert namespace!=os.readlink('/proc/self/ns/net')
        installed=isolated([py,'-m','pip','--isolated','install','--no-index','--find-links',str(wheels),'--require-hashes','-r',str(hashed)],env)
        checked=isolated([py,'-m','pip','check'],env).strip()
        listing=json.loads(isolated([py,'-m','pip','list','--format=json'],env))
        assert {normal(x['name']):x['version'] for x in listing if normal(x['name'])!='pip'}==req
        test=isolated([py,'-m','pytest','-q','-p','no:cacheprovider','foundation/tests'],env).strip()
        save('python-clean.results.json',{'status':'pass','platform':'linux/amd64 CPython 3.13.5','wheels':found,'installed':listing,'pip_check':checked,'pytest':test,'offline_netns':namespace,'runner_netns':os.readlink('/proc/self/ns/net'),'production':False})
    elif which=='node':
        src=p/'frontend';src.mkdir()
        for f in (R/'closeout/frontend').iterdir(): shutil.copy2(f,src/f.name)
        archive=R/'evidence/ci-archive/46810075474/original.zip'
        assert hashlib.sha256(archive.read_bytes()).hexdigest()=='d03f9b9d879613057fb7692bb2ac789cb8419cf55e6032c27a551b40bbe18d31'
        with zipfile.ZipFile(archive) as z: lock_bytes=z.read('frontend.package-lock.json')
        assert hashlib.sha256(lock_bytes).hexdigest()=='58e434514a884aaea6d82d185597065d2b86249144279883e73d233deece2509'
        (src/'package-lock.json').write_bytes(lock_bytes)
        lf=json.loads((src/'package-lock.json').read_text())
        for k,x in lf['packages'].items():
            if k:
                assert x.get('resolved','').startswith('https://registry.npmjs.org/') and x.get('integrity','').startswith('sha512-'),k
        shutil.copy2(src/'package-lock.json',E/'frontend.package-lock.json')
        run(['npm','ci','--ignore-scripts','--no-audit','--no-fund'],env,src)
        shutil.rmtree(src/'node_modules')
        namespace=isolated([sys.executable,'-c',"import os,socket; assert {name for _,name in socket.if_nameindex()}=={'lo'}; print(os.readlink('/proc/self/ns/net'))"],env,src).strip()
        assert namespace!=os.readlink('/proc/self/ns/net')
        isolated(['npm','ci','--offline','--ignore-scripts','--no-audit','--no-fund'],env,src)
        assert (src/'package-lock.json').read_bytes()==lock_bytes
        typed=isolated(['npm','run','typecheck'],env,src)
        built=isolated(['npm','run','build'],env,src)
        assets={str(f.relative_to(src/'dist')):hashlib.sha256(f.read_bytes()).hexdigest() for f in (src/'dist').rglob('*') if f.is_file()}
        assert 'index.html' in assets and any(k.endswith('.js') for k in assets)
        versions={k:lf['packages']['node_modules/'+k]['version'] for k in ('vue','vite','typescript')}
        assert versions=={'vue':'3.5.44','vite':'8.3.5','typescript':'5.8.3'}
        notices={}
        for k,x in lf['packages'].items():
            if not k: continue
            d=src/k
            if d.is_dir():
                notices[k]={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in d.iterdir() if f.is_file() and re.match(r'(?i)^(licen[sc]e|copying|notice)',f.name)}
        save('npm-notices.results.json',{'installed_notice_hashes':notices,'optional_uninstalled':sorted(k for k in lf['packages'] if k and k not in notices)})
        save('frontend-build.results.json',{'status':'pass','versions':versions,'node':run(['node','--version'],env).strip(),'npm':run(['npm','--version'],env).strip(),'package_count':len(lf['packages'])-1,'lock_sha256':hashlib.sha256(lock_bytes).hexdigest(),'lock_source':'immutable prior CI ZIP; no resolve','lock_unchanged':True,'license_inventory':{k:x.get('license','review_required') for k,x in lf['packages'].items() if k},'typecheck':typed,'build':built,'dist_hashes':assets,'offline_netns':namespace,'runner_netns':os.readlink('/proc/self/ns/net'),'scope':'synthetic Vite+Vue TS application, not production app or DOM browser test'})
    else: raise ValueError(which)
