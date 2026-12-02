"""Fetch only an exact Vue standalone distribution; verify archive integrity before any execution."""
import base64,hashlib,json,os,pathlib,subprocess,sys,tarfile,tempfile,urllib.request
root=pathlib.Path(__file__).resolve().parents[1];v=json.loads((root/'ci-validation/versions.json').read_text()); cfg=v['vue']
e=root/'ci-evidence';e.mkdir(exist_ok=True);r={'status':'blocked','scope':'Vue standalone compiler and actual runtime; not full app build','version':cfg['version']}
try:
    with tempfile.TemporaryDirectory(prefix='r100-vue-') as td:
        p=pathlib.Path(td); archive=p/'vue.tgz'
        with urllib.request.urlopen(cfg['url'],timeout=30) as res:
            assert res.geturl()==cfg['url'];data=res.read(4*1024*1024+1)
        assert len(data)<=4*1024*1024
        digest='sha512-'+base64.b64encode(hashlib.sha512(data).digest()).decode();assert digest==cfg['integrity']
        archive.write_bytes(data);r['integrity']=digest
        with tarfile.open(archive,'r:gz') as t:
            member=t.getmember('package/dist/vue.global.prod.js');assert member.isfile() and 0<member.size<1024*1024
            js=p/'vue.global.prod.js';js.write_bytes(t.extractfile(member).read())
        r['bundle_sha256']=hashlib.sha256(js.read_bytes()).hexdigest()
        home=p/'home';home.mkdir();env={'PATH':os.environ['PATH'],'HOME':str(home),'LANG':'C.UTF-8'}
        proc=subprocess.run(['node',str(root/'ci-validation/vue_probe.cjs'),str(js),cfg['version']],env=env,capture_output=True,text=True,timeout=20)
        assert proc.returncode==0, 'vue runtime smoke failed'
        result=json.loads(proc.stdout);assert result['version']==cfg['version'] and result['compiled_template'] and result['reactive_update'] and result['unmount']
        r['runtime']=result;r['status']='pass'
except Exception as ex:
    r['status']='fail';r['error']=type(ex).__name__
(e/'vue-probe.results.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r));sys.exit(0 if r['status']=='pass' else 1)
