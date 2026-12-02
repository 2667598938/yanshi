"""Candidate license inventory, not legal or production approval."""
import collections,json,pathlib,sys
R=pathlib.Path(__file__).resolve().parents[1];E=R/'closeout-evidence'
p=json.loads((E/'python-clean.results.json').read_text());n=json.loads((E/'frontend-build.results.json').read_text());notes=json.loads((E/'npm-notices.results.json').read_text())
allowed={'MIT','BSD-2-Clause','BSD-3-Clause','ISC','0BSD','Apache-2.0','PSF-2.0','MPL-2.0','Apache-2.0 OR BSD-2-Clause','BSD-2-Clause OR Apache-2.0'}
rows=[]
for name,x in p['wheels'].items():
 expr=x.get('wheel_license_expression') or x['license']
 if name=='packaging' and expr=='review_required':
  classifiers=x.get('wheel_license_classifiers',[])
  if any('Apache Software License' in c for c in classifiers) and any('BSD License' in c for c in classifiers):expr='Apache-2.0 OR BSD-2-Clause'
 rows.append({'ecosystem':'python','name':name,'version':x['version'],'license':expr,'notice_files':x.get('notice_files',{}),'review':'candidate_compatible' if expr in allowed else 'manual_required'})
for k,expr in n['license_inventory'].items():rows.append({'ecosystem':'npm','name':k,'license':expr,'installed':k in notes['installed_notice_hashes'],'notice_files':notes['installed_notice_hashes'].get(k,{}),'review':'candidate_compatible' if expr in allowed else 'manual_required'})
unknown=[r['name'] for r in rows if r['review']=='manual_required']
out={'status':'pass' if not unknown else 'review_required','scope':'86 locked package entries metadata and installed notice inventory, not production distribution approval','counts':dict(collections.Counter(r['license'] for r in rows)),'entries':len(rows),'unknown':unknown,'entries_detail':rows,'obligations':{'MPL-2.0':'review file-level source availability and notices if distributing modified covered files','Apache-2.0':'preserve license, notices and modification statements when applicable','permissive_and_PSF':'retain applicable copyright/license notices','Garage':'separate AGPL or actual image license review before production selection','other_toolchain':'base images, AWS CLI, runner actions, Gitleaks not covered by 86 package entries; inventory separately before production','vulnerability_audit':'not_run; no vulnerability-free claim'}}
(E/'dependency-license.results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='entries_detail'}));sys.exit(0 if not unknown else 1)
