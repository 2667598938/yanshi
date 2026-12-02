"""Review-only gate: no implementation or authorization side effects."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
E = ROOT/'evidence'


def main():
    local=json.loads((E/'local-validation.results.json').read_text())
    pg=json.loads((E/'pg-probe.results.json').read_text())
    env=json.loads((E/'environment-observation.json').read_text())
    items=[
      {'id':'A00-01','status':'partial','reason':'Verified remote baseline; local independent branch only, not a clone or descendant. No remote R1 branch.'},
      {'id':'A00-02','status':'partial','reason':'Observed Python and TypeScript lock verified; wheel hashes, Vue, PG/Redis/object-store versions/digests and licenses still pending.'},
      {'id':'A00-03','status':'partial','reason':'Fresh temporary venv, sanitized environment and Python socket guard tested; OS network namespace denied; Compose runtime isolation not exercised.'},
      {'id':'A00-04','status':'blocked' if pg['status']!='pass' else 'review_required','reason':'PG fixture, lock/CAS, rollback and uniqueness scripts prepared; current server evidence is '+pg['status']+'.'},
      {'id':'A00-05','status':'partial' if local['status']=='pass' else 'blocked','reason':'Local runner executed; no remote CI configuration/required checks installed or verified.'},
      {'id':'A00-06','status':'pass' if local.get('codegen_evidence',{}).get('allowed') is False and local['status']=='pass' else 'blocked','reason':'Formal code generation denied; 7 source SHA references pinned; no claim of full OpenAPI validation.'},
      {'id':'A00-07','status':'partial','reason':'Structured log allowlist tested; real PG backup/restore evidence unavailable.'},
      {'id':'A00-08','status':'blocked','reason':'Independent admission still blocked. R1-01 identity contracts and implementation require separate authorization.'}
    ]
    out={'scope':'R1-00 admission review; not a production gate certificate','local_checks':local['status'],'local_passed':local['local_checks_passed'],'local_total':local['local_checks_total'],'database_probe':pg['status'],'os_network_namespace':env['os_network_namespace_probe']['exit'],'checks':items,'ready_for_r1_01':False,'status':'blocked','formal_business_tests':0,'next_authorization_required':True}
    (E/'r1-00-admission.results.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(out,indent=2,ensure_ascii=False))
    return 2
if __name__=='__main__': raise SystemExit(main())
