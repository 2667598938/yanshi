#!/usr/bin/env bash
# Runs after the shared API and web images have been built on a fresh hosted runner.
set -Eeuo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ ! -e /opt/yanshi/compose.yaml ]] && sudo test ! -e /etc/yanshi/release.env || exit 1
sha=$(git rev-parse HEAD)
registry_id=$(docker run --rm -d -p 127.0.0.1::5000 registry:2)
trap 'docker stop "$registry_id" >/dev/null' EXIT
registry=$(docker port "$registry_id" 5000/tcp)
curl --noproxy '*' --retry 10 --retry-connrefused -fsS "http://$registry/v2/" >/dev/null

publish_fixture() {
  local repo="$registry/yanshi-$1"
  docker tag "yanshi-$1:ci" "$repo:ci"
  docker push "$repo:ci" >&2
  docker image inspect "$repo:ci" --format '{{range .RepoDigests}}{{println .}}{{end}}' |
    awk -F@ -v repo="$repo" '$1 == repo { print; exit }'
}
api=$(publish_fixture api)
web=$(publish_fixture web)
sudo install -D -m 0644 deploy/aliyun/compose.yaml /opt/yanshi/compose.yaml
sed -e "s/REPLACE_WITH_96_HEX_CHARACTERS/$(openssl rand -hex 48)/" \
    -e "s/REPLACE_WITH_ANOTHER_96_HEX_CHARACTERS/$(openssl rand -hex 48)/" \
    -e 's/REPLACE_WITH_REAL_ADMIN_EMAIL/123456@qq.com/' \
    -e 's/REPLACE_WITH_STRONG_UNIQUE_PASSWORD/CI-only-Password-2026!/' \
    -e 's/REPLACE_WITH_REAL_EMAIL/ci@example.invalid/g' \
    -e 's/REPLACE_WITH_SMTP_AUTHORIZATION_CODE/ci-fixture/' \
    -e 's/SMTP_HOST=smtp.qq.com/SMTP_HOST=smtp.example.invalid/' \
    -e 's|/prod.sqlite|/ci-custom.sqlite|' deploy/aliyun/server.env.example |
  sudo install -m 0600 /dev/stdin /etc/yanshi/server.env

deploy() { sudo env YANSHI_CONFIRM_DEPLOY=YES bash deploy/aliyun/deploy.sh "$1" "$api" "$web"; }
dc() { sudo docker compose --env-file /etc/yanshi/release.env -p yanshi -f /opt/yanshi/compose.yaml "$@"; }
deploy "$sha"
printf 'RELEASE_SHA=%s\nAPI_IMAGE=%s\nWEB_IMAGE=%s\n' "$sha" "$api" "$web" |
  sudo cmp - /etc/yanshi/release.env
dc exec -T api python -c '
from pathlib import Path
from app.config import Settings
p = Settings().image_directory / "ci-attachment.bin"
p.parent.mkdir(parents=True, exist_ok=True)
p.write_bytes(b"yanshi\x00ci")
'

# A mistyped path during an update must leave the current containers serving.
previous_api=$(dc ps -q api)
sudo sed -i 's|/ci-custom.sqlite|/missing-ci.sqlite|' /etc/yanshi/server.env
if deploy "$sha"; then echo 'Missing release database was accepted' >&2; exit 1; fi
sudo sed -i 's|/missing-ci.sqlite|/ci-custom.sqlite|' /etc/yanshi/server.env
[[ $(dc ps -q api) == "$previous_api" ]]
curl --noproxy '*' -fsS http://127.0.0.1:18080/health/ready

deploy "$sha"
sudo test ! -e /etc/yanshi/previous-release.env
scheduled_log=$(sudo bash deploy/aliyun/backup.sh)
printf '%s\n' "$scheduled_log"
grep -Fq '隔离恢复校验通过' <<<"$scheduled_log"
dc run -T --rm --no-deps -v /var/backups/yanshi:/backup:ro api python -c '
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from app.services.backup import verify_and_restore
backups = sorted(Path("/backup").glob("yanshi-backup-*.zip"))
assert len(backups) == 2, "Expected both the pre-migration and scheduled backups"
for archive in backups:
    with TemporaryDirectory() as scratch:
        target = Path(scratch) / "restored"
        verify_and_restore(archive, target)
        assert (target / "uploads/ci-attachment.bin").read_bytes() == b"yanshi\x00ci"
        with sqlite3.connect(target / "database.sqlite") as db:
            assert db.execute("SELECT email FROM users WHERE role=?", ("admin",)).fetchone() == ("123456@qq.com",)
'
echo "Aliyun deployment, revision checks, retry and backup restore passed for $sha"
