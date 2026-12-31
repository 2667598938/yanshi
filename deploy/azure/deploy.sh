#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
[[ $(id -u) == 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
[[ $# == 3 && $1 =~ ^[0-9a-f]{40}$ && $2 =~ ^sha256:[0-9a-f]{64}$ && $3 =~ ^sha256:[0-9a-f]{64}$ ]] || {
  echo 'Usage: yanshi-deploy COMMIT_SHA API_DIGEST WEB_DIGEST' >&2; exit 2;
}
exec 9>/var/lock/yanshi-deploy.lock
flock -n 9 || { echo 'Another release or backup is running.' >&2; exit 1; }
trap 'echo "Release failed. Check logs; database/image rollback is NOT automatic." >&2' ERR
sha=$1
export API_IMAGE="ghcr.io/2667598938/yanshi-api@$2"
export WEB_IMAGE="ghcr.io/2667598938/yanshi-web@$3"
compose() { docker compose -p yanshi -f /opt/yanshi/compose.yaml "$@"; }
[[ -r /etc/yanshi/server.env && -f /opt/yanshi/compose.yaml ]]
# Compose re-reads both files on every invocation. Never migrate after a config swap.
release_inputs() { sha256sum /etc/yanshi/server.env /opt/yanshi/compose.yaml; }
inputs=$(release_inputs)
check_inputs() {
  local current
  current=$(release_inputs)
  [[ $current == "$inputs" ]] || { echo 'Release inputs changed. Recheck backup target.' >&2; exit 1; }
}
compose config --quiet
compose pull
# Check production configuration without printing secrets or changing business data.
database_state=$(compose run -T --rm --no-deps api python -c '
import sqlite3
from contextlib import closing
from app.config import Settings
from importlib.metadata import version
from pathlib import Path
from sqlalchemy.engine import make_url
s=Settings()
data_root=Path("/var/lib/yanshi")
try:
    url=make_url(s.database_url)
except Exception:
    raise SystemExit("Invalid DATABASE_URL") from None
if (url.drivername not in ("sqlite", "sqlite+pysqlite") or not url.database
        or url.host or url.port or url.username or url.password or "uri" in url.query):
    raise SystemExit("Azure release requires a SQLite file on the data volume")
database=Path(url.database)
if (not database.is_absolute() or ".." in database.parts or database.is_symlink()
        or any(parent.is_symlink() for parent in database.parents)
        or data_root not in database.resolve().parents):
    raise SystemExit("Database must stay on the data volume")
if s.room_sfu_enabled:
    raise SystemExit("ROOM_SFU_ENABLED must remain false pending #426 and #431")
assert s.environment=="production", "Production settings required"
assert len(s.jwt_secret)>=48 and len(s.ai_key_enc_secret)>=48, "Strong independent secrets required"
assert s.public_origin=="https://duzhi.xin" and s.cors_list==["https://duzhi.xin"], "Unexpected public origin"
assert s.image_storage in ("local","qiniu"), "Supported image storage required"
if s.image_storage=="qiniu":
    assert s.qiniu_access_key and s.qiniu_secret_key and s.qiniu_bucket, "Qiniu credentials required when enabled"
else:
    assert data_root in s.image_directory.resolve().parents, "Local image directory must stay on the data volume"
assert not s.mail_console, "Production must not log email codes"
if s.registration_open:
    assert s.smtp_host and s.smtp_user and s.smtp_password, "SMTP required before opening registration"
assert len(s.admin_password)>=12 and len(s.admin_password.encode())<=72, "Strong administrator password required"
assert not any("REPLACE_WITH" in str(v) for v in s.model_dump().values()), "Replace template values first"
assert tuple(map(int,version("cryptography").split(".")[:3])) >= (50,0,2), "Security dependency upgrade required"
if not database.parent.is_dir():
    raise SystemExit("Missing database directory")
if not database.exists():
    print("missing")
elif not database.is_file():
    raise SystemExit("Invalid database file")
else:
    # Even a nonzero SQLite file can be a newly initialized, empty catalog.
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        objects = dict(db.execute(
            "SELECT name, type FROM sqlite_schema WHERE name NOT GLOB ?", ("sqlite_*",)
        ))
        if objects:
            from alembic.config import Config
            from alembic.script import ScriptDirectory

            required = {
                "users": {"id", "email", "password_hash", "daily_goal_min", "target_school"},
                "official_events": {"id", "title", "event_date", "year"},
                "alembic_version": {"version_num"},
            }
            for name, columns in required.items():
                if objects.get(name) != "table" or not columns.issubset(
                    row[1] for row in db.execute(f"PRAGMA table_info({name})")
                ):
                    raise SystemExit("Database does not match the Yanshi schema")
            revisions = db.execute("SELECT version_num FROM alembic_version LIMIT 2").fetchall()
            scripts = ScriptDirectory.from_config(Config("alembic.ini"))
            supported = {revision.revision for revision in scripts.walk_revisions()}
            if len(revisions) != 1 or revisions[0][0] not in supported:
                raise SystemExit("Unsupported Yanshi migration revision")
    print("present" if objects else "empty")')
first_release=true
if [[ -e /etc/yanshi/release.env || -L /etc/yanshi/release.env ||
      -e /etc/yanshi/previous-release.env || -L /etc/yanshi/previous-release.env ]]; then
  first_release=false
fi
case "$database_state" in
  present) ;;
  empty|missing)
    if [[ $first_release != true ]]; then
      echo 'Existing release database is missing or empty. Check DATABASE_URL and the data volume.' >&2
      exit 1
    fi ;;
  *) echo 'Unexpected database preflight result.' >&2; exit 1 ;;
esac
echo 'Production configuration preflight passed'
check_inputs
compose stop web api
check_inputs
if [[ $database_state != missing ]]; then
  report=$(compose run -T --rm --no-deps -v /var/backups/yanshi:/backup api \
    python scripts/backup.py --output /backup --keep 14 --verify-restore)
  grep -Fxq '隔离恢复校验通过' <<<"$report" || { echo 'Missing restore confirmation.' >&2; exit 1; }
  printf '%s\n' "$report"
fi
check_inputs
compose run --rm --no-deps api python -m alembic upgrade head
if [[ $first_release == true ]]; then
  compose run --rm --no-deps api python -m app.seed --quiet
fi
compose up -d --force-recreate --wait --wait-timeout 120 api web
curl --fail --silent --show-error http://127.0.0.1:18080/health/ready
if [[ -f /etc/yanshi/release.env ]]; then
  cp /etc/yanshi/release.env /etc/yanshi/previous-release.env
fi
printf 'RELEASE_SHA=%s\nAPI_IMAGE=%s\nWEB_IMAGE=%s\n' "$sha" "$API_IMAGE" "$WEB_IMAGE" > /etc/yanshi/release.env.new
mv /etc/yanshi/release.env.new /etc/yanshi/release.env
echo
echo "YANSHI_DEPLOY_OK $sha"
