import json
from pathlib import Path
from migrate import execute, ROOT
contract=json.loads((ROOT/'evidence/field-inventory.json').read_text())
sql="""COPY (SELECT table_name,column_name,udt_name,is_nullable,column_default FROM information_schema.columns WHERE table_schema='yanshi_a1' ORDER BY table_name,ordinal_position) TO STDOUT WITH CSV HEADER;"""
r=execute(sql)
if r.returncode: raise RuntimeError(r.stderr)
import csv,io
actual={(x['table_name'],x['column_name']):x for x in csv.DictReader(io.StringIO(r.stdout))}
types={'UUID':'uuid','TIMESTAMPTZ':'timestamptz','BIGINT':'int8','INTEGER':'int4','TEXT':'text','BYTEA':'bytea','JSONB':'jsonb','BOOLEAN':'bool'}
results=[]
for table in contract['tables']:
 for field in table['fields']:
  a=actual.get((table['table'],field['name']))
  ok=a is not None and a['udt_name']==types[field['type']] and (a['is_nullable']=='YES')==field['nullable']
  default=field['default_candidate']
  if a:
   expected={'server_uuid':'gen_random_uuid()','server_utc':'CURRENT_TIMESTAMP','0':'0'}.get(default,'')
   ok=ok and a['column_default']==expected
  results.append({'table':table['table'],'column':field['name'],'status':'pass' if ok else 'fail','actual':a})
report={'exit_code':r.returncode,'expected_columns':246,'actual_columns':len(actual),'results':results,'status':'pass' if len(actual)==246 and all(x['status']=='pass' for x in results) else 'fail'}
(ROOT/'evidence/catalog-comparison.json').write_text(json.dumps(report,indent=2)+'\n')
print(report['status'],len(results));raise SystemExit(report['status']!='pass')
