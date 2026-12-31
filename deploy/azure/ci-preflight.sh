#!/usr/bin/env bash
# Run only inside the networkless CI API container with fresh tmpfs mounts.
# Compose and health polling are simulated. The deployment script, settings,
# SQLite snapshot, restore verification and rotation run unmodified.
set -Eeuo pipefail
[[ ${YANSHI_AZURE_CI:-} == 1 && -f /.dockerenv && ! -S /var/run/docker.sock ]]
[[ ! -e /etc/yanshi/server.env && ! -e /etc/yanshi/release.env && ! -e /opt/yanshi/compose.yaml ]]
touch /etc/yanshi/server.env /opt/yanshi/compose.yaml
export ENVIRONMENT=production IMAGE_STORAGE=local IMAGE_DIRECTORY=/var/lib/yanshi/uploads
export JWT_SECRET="ci-$(printf '%060d' 1)" AI_KEY_ENC_SECRET="ci-$(printf '%060d' 2)"
export PUBLIC_ORIGIN=https://duzhi.xin CORS_ORIGINS=https://duzhi.xin
export ADMIN_PASSWORD=CI-only-Password-2026! REGISTRATION_OPEN=false MAIL_CONSOLE=false
export AUTH_PASSWORD_ONLY=true
api() { setpriv --reuid 10001 --regid 10001 --clear-groups "$@"; }
docker() {
  [[ $1 == compose ]] || return 90
  shift
  while [[ $1 == -p || $1 == -f || $1 == --env-file ]]; do shift 2; done
  case $1 in
    config|pull|up) return 0 ;;
    stop) echo stop >>/tmp/trace ;;
    run)
      shift
      while [[ $1 == --rm || $1 == --no-deps || $1 == -T ]]; do shift; done
      if [[ $1 == -v ]]; then
        [[ $2 == /var/backups/yanshi:/backup ]] || return 91
        shift 2
      fi
      [[ $1 == api ]] || return 92
      shift
      case "$*" in
        'python -m alembic upgrade head') echo migrate >>/tmp/trace ;;
        'python -m app.seed --quiet') echo seed >>/tmp/trace ;;
        'python scripts/backup.py '*)
          [[ " $* " == *' --verify-restore '* ]] || return 94
          case ${BACKUP_FAULT:-} in
            io) echo 'fixture backup I/O error' >&2; return 95 ;;
            silent) return 0 ;;
          esac
          api "$@" || return 1
          if [[ ${BACKUP_FAULT:-} == drift ]]; then echo '# drift' >>/etc/yanshi/server.env; fi
          echo verified >>/tmp/trace ;;
        *) api "$@" ;;
      esac ;;
    *) return 93 ;;
  esac
}
curl() { return 0; }
export -f docker api curl
deploy() {
  local expected=$1 status=0
  : >/tmp/trace
  bash /fixture/deploy.sh "$(printf '%040d' 1)" "sha256:$(printf '%064d' 2)" "sha256:$(printf '%064d' 3)" >/tmp/log 2>&1 || status=$?
  if [[ $expected == reject ]]; then
    [[ $status != 0 && ! -s /tmp/trace ]] || { cat /tmp/log /tmp/trace; exit 1; }
  elif [[ $expected == failed-* ]]; then
    [[ $status != 0 && $(cat /tmp/trace) == stop ]] || { cat /tmp/log /tmp/trace; exit 1; }
    case $expected in
      failed-restore) grep -Fq '外键校验失败' /tmp/log ;;
      failed-io) grep -Fq 'fixture backup I/O error' /tmp/log ;;
      failed-silent) grep -Fq 'Missing restore confirmation' /tmp/log ;;
    esac
  elif [[ $expected == drift ]]; then
    [[ $status != 0 && $(paste -sd, /tmp/trace) == stop,verified ]]
    grep -Fq 'Release inputs changed' /tmp/log
  else
    [[ $status == 0 && $(paste -sd, /tmp/trace) == "$expected" ]] || { cat /tmp/log /tmp/trace; exit 1; }
    if [[ $expected == *verified* ]]; then grep -Fq '隔离恢复校验通过' /tmp/log; fi
  fi
  echo "Azure preflight passed: ${2:-$expected}"
}
snapshot() {
  api python - "$1" "$2" <<'PY'
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from app.services.backup import sha256, verify_and_restore

archives = sorted(Path("/backup").glob("yanshi-backup-*.zip"))
assert len(archives) == int(sys.argv[1])
with tempfile.TemporaryDirectory() as scratch:
    target = Path(scratch) / "restored"
    verify_and_restore(archives[-1], target)
    with closing(sqlite3.connect(target / "database.sqlite")) as db:
        assert db.execute("SELECT name FROM marker").fetchall() == [(sys.argv[2],)]
    assert (target / "uploads" / "proof").read_bytes() == b"fixture"
    print("Restored", sys.argv[2], "SHA256", sha256(archives[-1]))
PY
}
url=sqlite:////var/lib/yanshi
export DATABASE_URL=$url/prod.sqlite
ROOM_SFU_ENABLED=true deploy reject "SFU override"
grep -Fq 'ROOM_SFU_ENABLED must remain false' /tmp/log
deploy stop,migrate,seed
# Genuine initial and current schemas, including the migration ledger.
api python -m alembic upgrade b964f68e6489
api cp /var/lib/yanshi/prod.sqlite /var/lib/yanshi/custom.sqlite
api python -m alembic upgrade head
api python - <<'PY'
from pathlib import Path
import sqlite3
import shutil

root = Path("/var/lib/yanshi")
(root / "uploads").mkdir()
(root / "uploads" / "proof").write_bytes(b"fixture")
for name in ("broken", "unknown", "unversioned", "multiple", "partial"):
    shutil.copyfile(root / "custom.sqlite", root / (name + ".sqlite"))
with sqlite3.connect(root / "partial.sqlite") as db:
    db.execute("ALTER TABLE users RENAME COLUMN daily_goal_min TO unrelated")
with sqlite3.connect(root / "views.sqlite") as db:
    db.execute("CREATE VIEW unrelated AS SELECT 1")
with sqlite3.connect(root / "unknown.sqlite") as db:
    db.execute("UPDATE alembic_version SET version_num = 'unknown'")
with sqlite3.connect(root / "unversioned.sqlite") as db:
    db.execute("DROP TABLE alembic_version")
with sqlite3.connect(root / "multiple.sqlite") as db:
    db.execute("INSERT INTO alembic_version VALUES ('other')")
for name in ("prod", "custom", "broken", "foreign", "version-only"):
    with sqlite3.connect(root / (name + ".sqlite")) as db:
        db.execute("CREATE TABLE marker (name TEXT PRIMARY KEY)")
        db.execute("INSERT INTO marker VALUES (?)", (name,))
        if name == "version-only":
            db.execute("CREATE TABLE alembic_version (version_num TEXT)")
            db.execute("INSERT INTO alembic_version VALUES ('b964f68e6489')")
        if name == "broken":
            db.execute("CREATE TABLE child (name TEXT REFERENCES marker(name))")
            db.execute("INSERT INTO child VALUES ('missing')")
(root / "empty.sqlite").touch()
with sqlite3.connect(root / "no-tables.sqlite") as db:
    db.execute("VACUUM")
assert (root / "no-tables.sqlite").stat().st_size > 0
(root / "outside.sqlite").symlink_to("/tmp/old-default.sqlite")
PY
deploy stop,verified,migrate
snapshot 1 prod
api mv /var/lib/yanshi/prod.sqlite /tmp/old-default.sqlite
export DATABASE_URL=$url/custom.sqlite
deploy stop,verified,migrate
snapshot 2 custom
BACKUP_FAULT=io deploy failed-io
BACKUP_FAULT=silent deploy failed-silent
snapshot 2 custom
api ln -s /var/lib/yanshi /var/lib/yanshi/alias
DATABASE_URL=$url/alias/custom.sqlite deploy reject "symlink parent"
reject_wrong_database() {
  local name
  for name in foreign version-only unknown unversioned multiple partial views; do
    export DATABASE_URL=$url/$name.sqlite
    deploy reject "wrong database $name"
    grep -Eq 'Database does not match the Yanshi schema|Unsupported Yanshi migration revision' /tmp/log
  done
}
reject_wrong_database
for invalid in "$url/missing.sqlite" "$url/empty.sqlite" "$url/no-tables.sqlite" "$url/outside.sqlite" \
               "sqlite:////tmp/old-default.sqlite" "sqlite:///:memory:" "postgresql://localhost/fixture"; do
  export DATABASE_URL=$invalid
  deploy reject "rejected fixture ${invalid##*/}"
done
# With no release marker, importing an existing DB still requires a verified snapshot.
mv /etc/yanshi/release.env /tmp/last-release
DATABASE_URL=$url/missing.sqlite deploy reject "previous marker only"
mv /etc/yanshi/previous-release.env /tmp/older-release
reject_wrong_database
export DATABASE_URL=$url/custom.sqlite
deploy stop,verified,migrate,seed
snapshot 3 custom
export DATABASE_URL=$url/broken.sqlite
deploy failed-restore
snapshot 3 custom
compgen -G '/backup/*.zip.unverified' >/dev/null
export DATABASE_URL=$url/custom.sqlite
bash /fixture/backup.sh >/tmp/scheduled
grep -Fq '隔离恢复校验通过' /tmp/scheduled
snapshot 4 custom

BACKUP_FAULT=drift deploy drift
snapshot 5 custom
mv /etc/yanshi/release.env /tmp/last-import
export DATABASE_URL=$url/empty.sqlite
deploy stop,verified,migrate,seed "first release with an empty file"
