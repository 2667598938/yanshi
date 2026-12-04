import sys,json,pathlib,os,sqlite3,hashlib
ROOT=pathlib.Path('/workspace/yanshi-live-fixes');sys.path.insert(0,str(ROOT/'server'))
state=pathlib.Path(json.loads(pathlib.Path('/tmp/yanshi-live-loop-state.json').read_text())['state'])
assert state.parent==pathlib.Path('/tmp') and state.name.startswith('yanshi-live-loop-')
from app.config import Settings
from app.services.backup import create_backup,verify_and_restore
settings=Settings(_env_file=None,database_url='sqlite:///'+str(state/'synthetic.sqlite'),image_directory=state/'uploads',image_storage='local')
back=create_backup(settings,state/'backups');target=state/'restored';verify_and_restore(back,target)
def fingerprint(file):
 with sqlite3.connect(file) as db:
  assert db.execute('PRAGMA integrity_check').fetchone()==('ok',)
  assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
  out={}
  for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
   rows=db.execute('SELECT * FROM "'+name.replace('"','""')+'"').fetchall()
   values=sorted(json.dumps(row,ensure_ascii=False,default=lambda v:{'bytes':v.hex()},separators=(',',':')) for row in rows)
   out[name]={'count':len(rows),'sha256':hashlib.sha256('\n'.join(values).encode()).hexdigest()}
  return out
# Compare the consistent archive snapshot with restored output; live DB can continue maintenance writes.
import zipfile,tempfile
with tempfile.TemporaryDirectory(prefix='yanshi-backup-compare-') as tmp:
 with zipfile.ZipFile(back) as z:z.extract('database.sqlite',tmp)
 a=fingerprint(pathlib.Path(tmp)/'database.sqlite');b=fingerprint(target/'database.sqlite');assert a==b
result={'source':'d7db26f5a51d8bf7bbbeec422af3545a8cfd1a41','syntheticOnly':True,'backupVerified':True,'restoredToNewDirectory':True,'allTableFingerprintsMatch':True,'tables':a,'runtimeRestartPending':True}
pathlib.Path('/tmp/yanshi-live-backup-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'tables':len(a),'users':a['users']['count'],'learning_records':a['learning_records']['count'],'restore_verified':True}))
