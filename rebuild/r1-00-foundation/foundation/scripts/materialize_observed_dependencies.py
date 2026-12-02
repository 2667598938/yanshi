"""Offline probe-only dependency copy into a fresh temporary venv.
Copies installed distribution files, not original verified wheels; no network.
No third-party dependency bytes are included in the deliverable.
"""
import hashlib
import importlib.metadata as md
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def main():
    venv = Path(sys.argv[1]).resolve()
    tmp = Path(tempfile.gettempdir()).resolve()
    rel = venv.relative_to(tmp)
    if len(rel.parts) != 2 or not rel.parts[0].startswith('yanshi-r100-local-') or rel.parts[1] != 'venv':
        raise ValueError('not an isolated temporary venv')
    if not (venv / 'pyvenv.cfg').is_file(): raise ValueError('missing pyvenv.cfg')
    py = venv / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
    info = json.loads(subprocess.check_output([str(py), '-c', 'import sys,sysconfig,json; print(json.dumps({"prefix":sys.prefix,"base":sys.base_prefix,"purelib":sysconfig.get_path("purelib"),"platlib":sysconfig.get_path("platlib")}))'], text=True))
    if Path(info['prefix']).resolve() != venv or info['prefix'] == info['base']:
        raise ValueError('not isolated')
    target = Path(info['purelib']).resolve(); target.relative_to(venv)
    if Path(info['platlib']).resolve() != target:
        raise ValueError('separate platlib unsupported by this offline probe')
    target.mkdir(parents=True, exist_ok=True)
    lock = json.loads((ROOT/'foundation/contracts/toolchain-lock.candidate.json').read_text())
    copied = {}; all_digests = {}; files = 0; size = 0
    for name, version in sorted(lock['python_probe_dependencies'].items()):
        dist = md.distribution(name)
        if dist.version != version or not dist.files: raise ValueError('version or RECORD mismatch')
        base = Path(dist.locate_file('')).resolve(); per = []
        for entry in sorted(dist.files, key=str):
            r = Path(str(entry))
            # Exclude global script launchers, bytecode, and site initialization hooks.
            if r.is_absolute() or '..' in r.parts or '__pycache__' in r.parts or r.suffix=='.pyc': continue
            if r.suffix=='.pth' or r.name in ('sitecustomize.py','usercustomize.py'):
                raise ValueError('site startup hook is not permitted')
            src = Path(dist.locate_file(entry)).resolve(); src.relative_to(base)
            dst = target/r; dst.resolve().relative_to(target)
            data = src.read_bytes(); digest = hashlib.sha256(data).hexdigest()
            if str(r) in all_digests and all_digests[str(r)] != digest: raise ValueError('dependency file conflict')
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src,dst)
            if hashlib.sha256(dst.read_bytes()).hexdigest()!=digest: raise ValueError('copy integrity failure')
            all_digests[str(r)] = digest; per.append(str(r)+' '+digest); files+=1; size+=len(data)
        copied[name]={'version':version,'files':len(per),'installed_file_manifest_sha256':hashlib.sha256('\n'.join(per).encode()).hexdigest()}
    print(json.dumps({'packages':len(copied),'files':files,'bytes':size,'distributions':copied,'network_install':False,'verified_wheel_hashes':False,'copy_mode':'installed distribution files only; no system-site-packages'}))

if __name__=='__main__': main()
