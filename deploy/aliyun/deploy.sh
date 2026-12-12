#!/usr/bin/env bash
# 阿里云 ECS 手动发布脚本。只允许在用户确认后执行：
#   sudo env YANSHI_CONFIRM_DEPLOY=YES bash deploy.sh <40位commit> <api镜像@sha256> <web镜像@sha256>
# 不接受 :main 等可变 tag；必须使用 CI 记录过的完整 digest。
set -Eeuo pipefail
umask 077
[[ $(id -u) == 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
[[ ${YANSHI_CONFIRM_DEPLOY:-} == YES ]] || {
  echo 'Deployment is gated. Set YANSHI_CONFIRM_DEPLOY=YES only after the owner confirms.' >&2
  exit 2
}
[[ $# == 3 && $1 =~ ^[0-9a-f]{40}$ ]] || {
  echo 'Usage: sudo env YANSHI_CONFIRM_DEPLOY=YES yanshi-deploy COMMIT_SHA API_IMAGE@sha256 WEB_IMAGE@sha256' >&2
  exit 2
}
[[ $2 =~ ^[^[:space:]@]+@sha256:[0-9a-f]{64}$ && $3 =~ ^[^[:space:]@]+@sha256:[0-9a-f]{64}$ ]] || {
  echo 'Images must be immutable repo@sha256 references.' >&2
  exit 2
}

exec 9>/var/lock/yanshi-deploy.lock
flock -n 9 || { echo 'Another release or backup is running.' >&2; exit 1; }
trap 'echo "Release failed. Check logs; database/image rollback is NOT automatic." >&2' ERR

sha=$1
export API_IMAGE=$2
export WEB_IMAGE=$3
compose() { docker compose -p yanshi -f /opt/yanshi/compose.yaml "$@"; }
compose_run() { compose run -T --rm --no-deps "$@"; }

[[ -r /etc/yanshi/server.env && -f /opt/yanshi/compose.yaml ]] || {
  echo 'Missing /etc/yanshi/server.env or /opt/yanshi/compose.yaml.' >&2
  exit 1
}
compose config --quiet
compose pull

# 镜像必须带同一份 commit 的构建标记，防止把别的版本发上线。
api_revision=$(compose_run --entrypoint cat api .release-revision)
[[ $api_revision == "$sha" ]] || {
  echo "API image revision '$api_revision' does not match release '$sha'." >&2
  exit 1
}
check_version() {
  python3 -c '
import json, sys
if json.load(sys.stdin).get("source_sha") != sys.argv[1]:
    sys.exit(f"{sys.argv[2]} does not match release {sys.argv[1]}")
' "$sha" "$1"
}
compose_run --entrypoint cat web /usr/share/nginx/html/version.json | check_version "Web image"

# 生产配置预检：不打印任何密钥，失败即中止。
compose_run api python -c '
from importlib.metadata import version
from pathlib import Path
from sqlalchemy.engine import make_url
from app.config import Settings

s = Settings(_env_file=None)
assert s.environment == "production", "Production settings required"
assert s.public_origin.startswith("https://"), "HTTPS PUBLIC_ORIGIN required"
assert s.cors_list == [s.public_origin], "CORS must match PUBLIC_ORIGIN"
assert len(s.jwt_secret) >= 48, "JWT secret too short"
assert len(s.ai_key_enc_secret) >= 48, "AI key encryption secret too short"
assert s.jwt_secret != s.ai_key_enc_secret, "Secrets must be independent"
assert not s.auth_password_only, "Public QQ email login requires AUTH_PASSWORD_ONLY=false"
assert [x.strip() for x in s.auth_channels.split(",") if x.strip()] == ["email"], "Only email channel is allowed at launch"
assert {d.strip().lower() for d in s.auth_email_domains.split(",") if d.strip()} == {"qq.com"}, "Only QQ email is allowed at launch"
assert s.registration_open, "QQ email registration must be enabled"
assert not s.mail_console, "Production must not print email codes"
assert s.smtp_host and s.smtp_user and s.smtp_password, "SMTP required before registration"
assert not s.commerce_online_enabled, "Real payments must stay off until separate payment approval"
assert s.commerce_payment_mode == "manual", "Payment mode must stay manual at launch"
if s.room_sfu_enabled:
    assert s.room_sfu_url.startswith("wss://"), "ROOM_SFU_URL must be a browser-facing wss:// URL"
    assert s.room_sfu_api_key and s.room_sfu_api_secret, "LiveKit API key/secret required"
data_root = Path("/var/lib/yanshi")
database = make_url(s.database_url)
assert database.get_backend_name() == "sqlite" and database.database, "SQLite database file required"
assert data_root in Path(database.database).resolve().parents, "Database must stay on the data volume"
assert s.image_storage in ("local", "qiniu"), "Supported image storage required"
if s.image_storage == "qiniu":
    assert s.qiniu_access_key and s.qiniu_secret_key and s.qiniu_bucket, "Qiniu credentials required"
else:
    assert data_root in s.image_directory.resolve().parents, "Local images must stay on the data volume"
assert len(s.admin_password) >= 12 and len(s.admin_password.encode()) <= 72, "Strong administrator password required"
assert not any("REPLACE_WITH" in str(v) for v in s.model_dump().values()), "Replace template values first"
assert tuple(map(int, version("cryptography").split(".")[:3])) >= (50, 0, 2), "Security dependency upgrade required"
print("Production configuration preflight passed")
'

database_exists=$(compose_run api python -c 'from pathlib import Path; from sqlalchemy.engine import make_url; from app.config import Settings; print("yes" if Path(make_url(Settings().database_url).database).is_file() else "no")')
if [[ -f /etc/yanshi/release.env && $database_exists != yes ]]; then
  echo 'Existing release database is missing. Check DATABASE_URL and the data volume before updating.' >&2
  exit 1
fi
install -d -m 0700 /var/backups/yanshi
chown 10001:10001 /var/backups/yanshi
compose stop web api
if [[ $database_exists == yes ]]; then
  compose_run -v /var/backups/yanshi:/backup api \
    python scripts/backup.py --output /backup --keep 14 --verify-restore
  echo 'Pre-migration backup completed.'
fi
compose_run api python -m alembic upgrade head
# A migration may have succeeded before an interrupted first seed. Check the rows
# after upgrading so a retry can initialize the empty database.
needs_seed=$(compose_run api python -c '
from sqlalchemy import select
from app.config import Settings
from app.database import make_database
from app.models import User
_, sessions = make_database(Settings().database_url)
with sessions() as db:
    print("yes" if db.scalar(select(User.id).limit(1)) is None else "no")
')
if [[ $needs_seed == yes ]]; then
  compose_run api python -m app.seed --quiet
fi
# Existing sites may predate explicit provisioning; seed only this catalog.
compose_run api python -m app.reward_catalog_seed --apply
compose up -d --force-recreate --wait --wait-timeout 180 api web
curl --noproxy 127.0.0.1 --max-time 10 --fail --silent --show-error http://127.0.0.1:18080/health/ready
for path in /health/version /version.json; do
  curl --noproxy 127.0.0.1 --max-time 10 --fail --silent --show-error "http://127.0.0.1:18080$path" | check_version "$path"
done

# 运行时事实核验：公开登录策略与支付模式必须与发布门槛一致。
compose_run api python -c '
import json
import urllib.request

# Resolve the Compose service on its private network, even on proxy-configured hosts.
local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def read_public(path):
    with local.open("http://web:8080/api/v1/" + path, timeout=10) as response:
        return json.load(response)["data"]

public = read_public("config/public")
assert public["auth_password_only"] is False, "Public auth policy changed"
assert public["email_code_available"] is True, "QQ email code is not available"
assert public["registration_open"] is True, "Database registration switch is closed"
assert public["enabled_auth_channels"] == ["email"], "Unexpected public channel enabled"
products = read_public("commerce/products")
assert products["payment_mode"] == "manual", "Database payment mode is not manual"
assert products["purchasable"] is False, "Online purchasing is unexpectedly enabled"
print("Public auth and payment policy verified")
'

printf 'RELEASE_SHA=%s\nAPI_IMAGE=%s\nWEB_IMAGE=%s\n' "$sha" "$API_IMAGE" "$WEB_IMAGE" > /etc/yanshi/release.env.new
if [[ -f /etc/yanshi/release.env ]] && ! cmp -s /etc/yanshi/release.env /etc/yanshi/release.env.new; then
  cp /etc/yanshi/release.env /etc/yanshi/previous-release.env.new
  mv /etc/yanshi/previous-release.env.new /etc/yanshi/previous-release.env
fi
mv /etc/yanshi/release.env.new /etc/yanshi/release.env
echo
echo "YANSHI_DEPLOY_OK $sha"
