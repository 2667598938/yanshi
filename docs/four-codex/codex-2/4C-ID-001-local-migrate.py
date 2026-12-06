import importlib.util
from pathlib import Path
import subprocess
import sys
migration_file = Path.cwd() / "rebuild/r1-01a/tools/migrate.py"
spec = importlib.util.spec_from_file_location("migrate", migration_file)
migrations = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migrations)
psql = [
    "/tmp/yanshi-pg17/usr/lib/postgresql/17/bin/psql", "-X", "-v", "ON_ERROR_STOP=1",
    "-h", "/tmp/yanshi-a1-pg-socket", "-U", "yanshi_a1", "-d", "yanshi_a1_synthetic",
]
identity = subprocess.check_output(psql + ["-Atc", "SELECT current_database(),current_user; SHOW data_directory; SHOW listen_addresses;"], text=True).splitlines()
assert identity == ["yanshi_a1_synthetic|yanshi_a1", "/tmp/yanshi-id-pg-data", ""], identity
migrations.execute = lambda sql: subprocess.run(psql, input=sql, text=True)
raise SystemExit(migrations.migrate(sys.argv[1]).returncode)
