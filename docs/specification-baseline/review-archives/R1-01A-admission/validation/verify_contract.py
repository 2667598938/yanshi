"""Offline candidate contract checks. No business services, SQL or networking."""
from pathlib import Path
from collections import Counter
from graphlib import TopologicalSorter
from copy import deepcopy
import json
from jsonschema import Draft202012Validator, FormatChecker
P=Path(__file__).resolve().parents[1]; C=P/'contracts'
def get(n):return json.loads((C/n).read_text(encoding='utf-8'))
ct=get('ten-operation-contracts.candidate.json'); ops={x['operation_id']:x for x in ct['operations']}; assert len(ops)==10
scope=get('scope-and-requirements.json'); batches=scope['batch_operations']; assert set(batches['A'])==set(ops) and [len(batches[x]) for x in 'ABC']==[10,8,4];assert len(set(sum(batches.values(),[])))==22
assert len({x['id'] for x in scope['requirements']})==24
fields=[(x['operation_id'],f['position'],f['pointer']) for x in ops.values() for f in x['source_trace_positions']];assert len(set(fields))==len(fields)==54
v={}; positive=[];negative=[]
for id,o in ops.items():
 for suffix,kind in [('request','request_json_schema'),('response_200','response_200_json_schema')]:
  schema=o[kind];Draft202012Validator.check_schema(schema);vv=Draft202012Validator(schema,format_checker=FormatChecker());v[id,suffix]=vv
  data=o['fixture_'+suffix];vv.validate(data);positive.append(id+':'+suffix)
  bad=deepcopy(data);bad['__unregistered_field__']=True;assert not vv.is_valid(bad);negative.append(id+':'+suffix+':unexpected_field')
  for key in data:
   bad=deepcopy(data);del bad[key]
   if key in schema.get('required',[]) or 'oneOf' in schema:
    assert not vv.is_valid(bad),(id,suffix,key);negative.append(id+':'+suffix+':missing_'+key)
# Additional targeted structural negative cases.
def reject(id,side,data,label):
 assert not v['identity.'+id,side].is_valid(data),(id,label);negative.append(id+':'+label)
for x in ['12345','1234567','12a456',123456,'１２３４５６']:
 reject('challenge.verify','request',{'proof':x},'invalid_otp_'+str(len(negative)))
r=ops['identity.registration.confirm']['fixture_request']
for label,update in [('short_password',{'new_password':'a'*14}),('long_password',{'new_password':'a'*129}),('duplicate_documents',{'accepted_document_ids':r['accepted_document_ids']*2}),('empty_documents',{'accepted_document_ids':[]}),('bad_uuid',{'accepted_document_ids':['invalid']})]:reject('registration.confirm','request',{**r,**update},label)
reject('login','request',{'identifier':'test@example.invalid','password':'synthetic valid password','verification_ticket':'A'*43},'mixed_proofs')
reject('login','request',{},'no_proof')
v['identity.login','request'].validate({'verification_ticket':'A'*43});positive.append('identity.login:otp_variant_shape_only_default_disabled')
reject('session.refresh','request',{'refresh_token':'A'*43},'legacy_json_refresh')
for x in [-1,'-1','01',1]:reject('session.revoke','request',{'expected_revision':x},'invalid_revision_'+str(len(negative)))
reject('sessions.list','response_200',{'items':[{'id':'10000000-0000-4000-8000-000000000001','authenticated_at':'2026-12-02T05:00:00Z','expires_at':'2026-12-02T05:00:00Z','status':'active'}]},'missing_session_revision')
reject('challenge.verify','response_200',{'verification_ticket':'short','expires_at':'2026-12-02T05:00:00Z'},'short_ticket')
reject('login','response_200',{'session_id':'10000000-0000-4000-8000-000000000001','access_token':'A'*43,'expires_at':'not-a-date'},'invalid_timestamp')
lock=get('transaction-lock-plan.candidate.json'); seq=lock['order'];assert len(set(seq))==len(seq);graph={x:set() for x in seq}
for p in lock['command_paths']:
 idx=p['order_indices'];assert idx==sorted(set(idx)) and all(0<=i<len(seq) for i in idx)
 for a,b in zip(idx,idx[1:]):graph[seq[b]].add(seq[a])
order=list(TopologicalSorter(graph).static_order());assert len(order)==len(seq)
cases=get('runtime-acceptance.candidate.json')['tests'];assert len({x['id'] for x in cases})==len(cases)==48;assert all(x['result']=='not_run' and all(x[k] for k in ['fixture','action','expected','evidence']) for x in cases);assert {x['operation'] for x in cases if x['operation']!='all'}==set(ops)
pp=get('parallel-preparation.json'); r2=pp['preparation_lane']['requirements']; assert len({x['id'] for x in r2})==49 and len({x['group'] for x in r2})==15 and len(pp['research_lane']['operations'])==8
ad=get('admission-gates.json');assert ad['R1_00']['A00-08']=='blocked' and ad['R1_01A']['implementation']=='not_authorized_blocked_by_current_gate';assert len(ad['R1_01A']['F0'])==9 and ad['no_remote_writes']
res={'status':'pass','scope':'local JSON Schema and candidate structural checks only; no source-byte rehash, business runtime, DB concurrency, browser, external channel, CI or actual repository governance test','operation_count':len(ops),'source_trace_positions':len(fields),'request_response_schemas':20,'schema_positive':len(positive),'schema_negative_rejected':len(negative),'positive_checks':positive,'negative_checks':negative,'logical_lock_nodes':len(seq),'logical_lock_edges':sum(map(len,graph.values())),'logical_lock_commands':len(lock['command_paths']),'logical_lock_topological_order':order,'primary_requirements':24,'primary_batch_counts':dict(Counter(x['primary_batch'] for x in scope['requirements'])),'runtime_specs':len(cases),'runtime_not_run':len(cases),'R1_02_prepared_requirements':49,'F0_release_blocked':9,'implementation_admission':'blocked'}
print(json.dumps(res,ensure_ascii=False,indent=2))
