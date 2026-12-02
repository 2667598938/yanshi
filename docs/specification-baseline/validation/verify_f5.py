"""Offline verification of the F5 candidate research artifacts only. Python 3.10+, jsonschema.
Does not run the product, call external services, or change business code.
Run from any directory: python validation/verify_f5.py
"""
from pathlib import Path
from collections import Counter
from graphlib import TopologicalSorter
import csv, hashlib, json, copy
from jsonschema import Draft202012Validator
P=Path(__file__).resolve().parents[1]; C=P/'contracts'; E=P/'evidence'/'sources'
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def get(n):return load(C/n)
lock=get('f5-source-lock.json'); remote=get('f5-remote-source-verification.results.json'); assert lock['remote_commit']==remote['source_commit']
for r in lock['source_lock']:
 b=(P/r['snapshot']).read_bytes(); sha=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest(); assert hashlib.sha256(b).hexdigest()==r['sha256'] and sha==r['git_blob_sha']; target=r.get('target','docs/specification-baseline/contracts/operation-ids.source.txt').removeprefix('docs/specification-baseline/'); assert remote['source_blob_matches'][target]==sha
assert len(lock['source_lock'])==13
src=load(E/'F4-04/contracts/atomic-page-handoff.source.json')['requirements']; rows=get('f5-atomic-acceptance-matrix.candidate.json')['requirements']; R={r['id']:r for r in rows}; assert len(R)==len(rows)==len(src)==555; assert len({r['test_id'] for r in rows})==555; assert len({r['parent_decision'] for r in rows})==154
for x in src:
 r=R[x['id']]; assert all(r[k]==x[k] for k in ('id','requirement','parent_decision','prior_class','page_candidates','prior_operation_candidates'));assert r['production_acceptance']=='not_run'
counts=Counter(r['prior_class'] for r in rows); assert counts=={'direct-partial-candidate':340,'F5':114,'domain-gap':68,'F4':33}
schema=get('f5-row.schema.json'); Draft202012Validator.check_schema(schema); v=Draft202012Validator(schema)
assert all(v.is_valid(r) for r in rows)
# Actual negative tests of schema guards; not business tests.
mutants=[]
for label,field,val in [('bad-id','id','X'),('fake-pass','production_acceptance','pass'),('bad-class','prior_class','unknown'),('empty-test-id','test_id',''),('false-approved','spec_status','approved')]:
 bad=copy.deepcopy(rows[0]);bad[field]=val;mutants.append((label,bad))
for k in ['fixture','action','expected','evidence']:
 bad=copy.deepcopy(rows[0]);bad['case'][k]='';mutants.append(('empty-'+k,bad))
bad=copy.deepcopy(rows[0]);del bad['operation_trace'];mutants.append(('no-trace',bad))
assert all(not v.is_valid(b) for _,b in mutants)
with (C/'f5-atomic-acceptance-matrix.tsv').open(encoding='utf-8-sig',newline='') as f:tab=list(csv.DictReader(f,delimiter='\t'))
assert len(tab)==555 and {r['id'] for r in tab}==set(R)
for t in tab:
 r=R[t['id']]; assert t['原始需求']==r['requirement'] and t['测试ID']==r['test_id'] and t['真实验收']=='not_run';assert all(t[k]==r['case'][j] for k,j in [('输入','fixture'),('步骤','action'),('断言','expected'),('证据','evidence')])
inv=get('f5-invariant-test-specs.candidate.json')['tests'];assert len(inv)==114 and {r['id'] for r in inv}=={k for k,r in R.items() if r['prior_class']=='F5'} and all(r==R[r['id']] for r in inv)
au=load(E/'F4-04/contracts/direct-audit.results.json')['direct_scenarios']; back=get('f5-f4-remediation.candidate.json')['items'];assert len(back)==24 and {r['id'] for r in back}=={r['id'] for r in au if r['status']!='pass'};assert all(r['runtime_acceptance']=='not_run' for r in back)
ss=get('f5-slice-admission.candidate.json'); slices={s['id']:s for s in ss['slices']};assert len(slices)==20 and len(list(TopologicalSorter({k:s['requires'] for k,s in slices.items()}).static_order()))==20 and sum(s['assigned_atomic_count'] for s in slices.values())==555
ab=get('f5-activation-boundaries.candidate.json'); ar=ab['items'];assert len(ar)==555 and {r['id'] for r in ar}==set(R) and sum(r['activation_mode']!='scope_review_required' for r in ar)==39
for r in ar:assert r['work_slice_candidate']==R[r['id']]['implementation_slice_candidate'] and set(r['full_requirement_release_prerequisites_candidate'])<=set(slices) and not r['release_enabled'] and not r['implementation_authorized']
block=get('f5-blocker-release-gates.candidate.json')['blockers'];assert len(block)==11 and all(x['status']=='blocked' and not x['closed_by_F5'] for x in block)
first=get('f5-first-slice-admission.candidate.json');assert first['status']=='proposed_not_authorized' and len(first['items'])==8 and all(x['result']=='not_run' for x in first['items'])
flows=get('f5-cross-end-regression.candidate.json')['flows'];assert len(flows)==18 and all(f['production_acceptance']=='not_run' for f in flows)
ops=set((E/'operation-ids-v2.7.6.source.txt').read_text().split());cand=load(E/'v2.7.8/contracts/openapi-f3-priority-v2.7.8.candidate.json');co={op['operationId'] for methods in cand['paths'].values() for op in methods.values() if isinstance(op,dict) and 'operationId' in op};pg={p['id'] for p in load(E/'F4-04/contracts/page-registry.source.json')['pages']};assert (len(ops),len(co),len(pg))==(258,32,116)
for r in rows:
 t=r['operation_trace'];assert set(t['parent_candidates']+t['per_atom_prior_candidates'])<=ops|co;assert set(r['page_candidates'])<=pg
print(json.dumps({'result':'pass','scope':'source bytes and structural/trace validation only','remote_source_blob_matches':13,'requirements':555,'parents':154,'schema_positive':555,'schema_negative_rejections':len(mutants),'tsv_rows_verified':555,'invariants':114,'f4_open':24,'slices':20,'specific_cross_stage_rules':39,'blockers_open':11,'first_slice_checks_not_run':8,'historic_cross_end_regression_cases':18,'production_acceptance_not_run':555,'formal_operation_ids':258,'increment_candidate_operation_ids':32,'page_ids':116},ensure_ascii=False,indent=2))
