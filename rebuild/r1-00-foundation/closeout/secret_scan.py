"""Scoped, read-only Gitleaks scan. Never emit secret values."""
import hashlib,json,os,pathlib,re,secrets,shutil,stat,subprocess,sys,tarfile,tempfile,urllib.request,zipfile
R=pathlib.Path(__file__).resolve().parents[1]; E=R/'closeout-evidence';E.mkdir(exist_ok=True)
repo=R.parents[1]; root=R.relative_to(repo).as_posix()
url='https://github.com/gitleaks/gitleaks/releases/download/v8.30.0/gitleaks_8.30.0_linux_x64.tar.gz'
digest='79a3ab579b53f71efd634f3aaf7e04a0fa0cf206b7ed434638d1547a2470a66e'
result={'status':'fail','scope':'current tracked synthetic foundation files + two dedicated workflows and extracted original evidence ZIP entries only; no git history or old application scan','scanner':'gitleaks 8.30.0','release_sha256':digest}
with tempfile.TemporaryDirectory(prefix='r100-scan-') as tmp:
 p=pathlib.Path(tmp); tar=p/'tool.tar.gz'; tree=p/'scope';tree.mkdir()
 try:
  with urllib.request.urlopen(url,timeout=45) as r: tar.write_bytes(r.read(30*1024*1024))
  assert hashlib.sha256(tar.read_bytes()).hexdigest()==digest
  with tarfile.open(tar) as z:
   members=[m for m in z.getmembers() if pathlib.PurePosixPath(m.name).name=='gitleaks' and m.isfile()]
   assert len(members)==1
   exe=p/'gitleaks';exe.write_bytes(z.extractfile(members[0]).read());exe.chmod(0o700)
  files=subprocess.check_output(['git','ls-files','-z','--',root,'.github/workflows/r1-00-synthetic.yml','.github/workflows/r1-00-closeout.yml'],cwd=repo).decode().split('\0')
  files=[f for f in files if f]; total=0; expanded=0
  for n in files:
   src=repo/n
   assert src.is_file() and not src.is_symlink() and src.stat().st_size<=8*1024*1024
   if src.suffix=='.zip':
    with zipfile.ZipFile(src) as z:
     assert sum(x.file_size for x in z.infolist())<=16*1024*1024
     for item in z.infolist():
      if item.is_dir():continue
      q=pathlib.PurePosixPath(item.filename);assert not q.is_absolute() and '..' not in q.parts and not item.filename.endswith('.zip')
      dest=tree/(n+'.extracted')/q;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(item));expanded+=1
   else:
    dest=tree/n;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest);total+=1
  def scan(directory,label):
   report=p/(label+'.json')
   cmd=['sudo','-n','unshare','--net','--setgid',str(os.getgid()),'--setuid',str(os.getuid()),'env','-i','PATH='+os.environ['PATH'],'HOME='+str(p),str(exe),'dir',str(directory),'--redact=100','--no-banner','--report-format=json','--report-path='+str(report),'--exit-code=1']
   proc=subprocess.run(cmd,cwd=p,capture_output=True,text=True,timeout=90)
   hits=json.loads(report.read_text()) if report.exists() else []
   if proc.returncode not in (0,1) or (proc.returncode==1 and not hits):raise RuntimeError('scanner execution failed: '+str(proc.returncode))
   return proc.returncode,[{'rule':h.get('RuleID'),'path':str(h.get('File','')).replace(str(directory)+'/',''),'line':h.get('StartLine')} for h in hits]
  canary=p/'canary';canary.mkdir();(canary/'positive.txt').write_text('synthetic_detector_fixture = "ghp_'+secrets.token_hex(18)+'"\n')
  code,hits=scan(canary,'positive');assert code==1 and hits
  code,hits=scan(tree,'actual')
  result.update({'tracked_files':len(files),'plain_files':total,'archive_members':expanded,'positive_control':'pass','findings':hits,'finding_count':len(hits),'status':'pass' if code==0 and not hits else 'review_required'})
 except Exception as e:result['error']=type(e).__name__+': '+str(e)[:200]
(E/'secret-scan.results.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='findings'}))
sys.exit(0 if result['status']=='pass' else 1)
