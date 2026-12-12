"""Use only a disposable fixture; never run the pre-retirement cleaner."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "cleanup_dev.py"


def test_import_and_cli_cannot_open_database(tmp_path):
    fixture = tmp_path / "synthetic.sqlite"
    with sqlite3.connect(fixture) as db:
        db.execute("create table fixture (v text)")
        db.execute("insert into fixture values ('synthetic')")
    before = fixture.read_bytes()
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{fixture}", "ENVIRONMENT": "test"}
    code = """import runpy,sys
def deny(event,args):
    if event == 'sqlite3.connect':
        raise AssertionError('Database opened')
sys.addaudithook(deny)
runpy.run_path(sys.argv[1], run_name=sys.argv[2])
"""
    for name, args, status in [
        ("isolated_import", [], 0),
        ("__main__", [], 2),
        ("__main__", ["--apply", "--confirm", str(fixture)], 2),
    ]:
        run = subprocess.run(
            [sys.executable, "-I", "-c", code, str(SCRIPT), name, *args],
            env=env, cwd=tmp_path, capture_output=True, text=True, check=False,
        )
        assert run.returncode == status
        assert not run.stdout
        if name == "__main__":
            assert "未打开数据库" in run.stderr
        else:
            assert not run.stderr
        assert fixture.read_bytes() == before
    assert list(tmp_path.iterdir()) == [fixture]
