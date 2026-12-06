"""Exercise only the dedicated network-isolated synthetic container."""
import json
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DOCKER=['docker','--host=unix:///var/run/docker.sock']
meta=json.loads(subprocess.check_output(DOCKER+['inspect','yanshi-a1-pg-local']))[0]
assert meta['Config']['Labels']['yanshi.scope']=='synthetic-a1'
assert meta['HostConfig']['NetworkMode']=='none'
BASE=DOCKER+['exec','-i','yanshi-a1-pg-local','psql','-X','-v','ON_ERROR_STOP=1','-U','yanshi_a1','-d','yanshi_a1_synthetic']
results=[]
def run(name,sql,expected=0):
 r=subprocess.run(BASE,input=sql,text=True,capture_output=True)
 status='pass' if (r.returncode==0 if expected==0 else r.returncode!=0) else 'fail'
 item={'name':name,'command':'docker exec -i yanshi-a1-pg-local psql -X -v ON_ERROR_STOP=1 -U yanshi_a1 -d yanshi_a1_synthetic','exit_code':r.returncode,'expected':'success' if expected==0 else 'rejection','status':status,'stdout':r.stdout,'stderr':r.stderr}
 results.append(item)
 (ROOT/'evidence/migration-checks.json').write_text(json.dumps(results,indent=2)+'\n')
 if status=='fail': raise RuntimeError(name+': '+r.stderr)
 return r.stdout
up=(ROOT/'migrations/001.up.sql').read_text(); down=(ROOT/'migrations/001.down.sql').read_text()
run('target',"SELECT current_database(),current_user,current_setting('server_version');")
run('repeat_raw_migration_rejects_without_changes',up,1)
run('rollback',down)
run('reupgrade',up)
run('catalog',"SELECT table_name,column_name,data_type,is_nullable,column_default FROM information_schema.columns WHERE table_schema='yanshi_a1' ORDER BY table_name,ordinal_position; SELECT conname,pg_get_constraintdef(oid) FROM pg_constraint WHERE connamespace='yanshi_a1'::regnamespace ORDER BY conname; SELECT indexname,indexdef FROM pg_indexes WHERE schemaname='yanshi_a1' ORDER BY indexname;")
run('negative_revision',"INSERT INTO yanshi_a1.principals(kind,status,auth_epoch,permission_epoch,revision) VALUES('user','active',0,0,-1);",1)
run('forbidden_owner',"INSERT INTO yanshi_a1.principals(kind,status,auth_epoch,permission_epoch) VALUES('owner','active',0,0);",1)
run('missing_principal',"INSERT INTO yanshi_a1.accounts(principal_id,public_handle,status,registered_at,deletion_state) VALUES(gen_random_uuid(),'synthetic','active',now(),'none');",1)
run('global_guard_no_pointer',"INSERT INTO yanshi_a1.auth_target_guards(target_digest,purpose,active_challenge_id,normalization_version) VALUES(decode('00','hex'),'__all__',gen_random_uuid(),'email-v1');",1)
run('failed_migration_is_atomic',"BEGIN; CREATE TABLE yanshi_a1.failure_probe(id integer); SELECT 1/0; COMMIT;",1)
assert '0' in run('failure_probe_absent',"SELECT count(*) FROM pg_tables WHERE schemaname='yanshi_a1' AND tablename='failure_probe';")
run('second_rollback',down)
run('second_reupgrade',up)
print(json.dumps({'pass':sum(x['status']=='pass' for x in results),'fail':sum(x['status']=='fail' for x in results)}))
