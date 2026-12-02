import hashlib, json, pathlib, platform, subprocess, sys
if sys.flags.optimize: raise RuntimeError("Python optimization forbidden")
root = pathlib.Path(__file__).resolve().parents[1]
m = json.loads((root/'manifest.json').read_text())
v = json.loads((root/'ci-validation/versions.json').read_text())
assert len(m['files']) == 32
for f in m['files']:
    p = root/f['path']; assert p.is_file() and p.resolve().is_relative_to(root)
    b=p.read_bytes(); assert len(b)==f['bytes'] and hashlib.sha256(b).hexdigest()==f['sha256'],f['path']
assert platform.python_version() == v['python']
assert subprocess.check_output(['node','--version'],text=True).strip() == 'v'+v['node']
assert platform.machine() == 'x86_64'
evidence=root/'ci-evidence'; evidence.mkdir(exist_ok=True)
r={'status':'pass','original_hashes':32,'python':platform.python_version(),'node':v['node'],'machine':platform.machine(),'production_business_tests':0}
(evidence/'source-integrity.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
