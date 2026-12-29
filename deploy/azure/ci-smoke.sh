#!/usr/bin/env bash
# Runs only on the ephemeral GitHub runner, never against production state.
set -Eeuo pipefail
[[ ${GITHUB_ACTIONS:-} == true ]] || { echo 'This smoke script is for GitHub CI only.' >&2; exit 1; }
export API_IMAGE=yanshi-api:ci WEB_IMAGE=yanshi-web:ci
export DATA_VOLUME_NAME="yanshi-ci-${GITHUB_RUN_ID:?}-${GITHUB_RUN_ATTEMPT:?}"
dc() { sudo --preserve-env=API_IMAGE,WEB_IMAGE,DATA_VOLUME_NAME docker compose -p yanshi-ci -f deploy/azure/compose.yaml "$@"; }
cleanup() { dc logs --tail 60 api web; dc down; }
trap cleanup EXIT
sudo install -d -m 0700 /etc/yanshi
sudo tee /etc/yanshi/server.env >/dev/null <<'ENV'
ENVIRONMENT=production
DATABASE_URL=sqlite:////var/lib/yanshi/prod.sqlite
IMAGE_DIRECTORY=/var/lib/yanshi/uploads
JWT_SECRET=ci-only-not-a-real-secret-01234567890123456789012345678901234567890123456789
AI_KEY_ENC_SECRET=ci-only-not-a-real-key-98765432109876543210987654321098765432109876543210
PUBLIC_ORIGIN=https://duzhi.xin
CORS_ORIGINS=https://duzhi.xin
AUTH_PASSWORD_ONLY=true
REGISTRATION_OPEN=false
ADMIN_EMAIL=123456@qq.com
ADMIN_PASSWORD=CI-only-Password-2026!
IMAGE_STORAGE=qiniu
MAIL_CONSOLE=false
ENV
sudo chmod 0600 /etc/yanshi/server.env
dc config --quiet
source_revision=$(git rev-parse HEAD)
docker build --build-arg "SOURCE_REVISION=$source_revision" -f deploy/azure/Dockerfile.api -t "$API_IMAGE" .
docker build --build-arg "SOURCE_REVISION=$source_revision" -f deploy/azure/Dockerfile.web -t "$WEB_IMAGE" .
# Isolate even the simulated deployment paths from the runner and its Docker socket.
docker run --rm --network none --read-only --user 0:0 --entrypoint bash \
  --tmpfs /run/lock --tmpfs /etc/yanshi --tmpfs /opt/yanshi --tmpfs /tmp \
  --tmpfs /var/lib/yanshi:uid=10001,gid=10001 --tmpfs /backup:uid=10001,gid=10001 \
  --mount "type=bind,src=$PWD/deploy/azure,dst=/fixture,readonly" \
  -e YANSHI_AZURE_CI=1 "$API_IMAGE" /fixture/ci-preflight.sh
docker run --rm -i --network none "$API_IMAGE" python - <<'PY'
import subprocess

import pymupdf

with pymupdf.open() as text_pdf, pymupdf.open() as scanned_pdf:
    expected = '简体中文测试'
    source_page = text_pdf.new_page(width=500, height=220)
    source_page.insert_text((30, 90), expected, fontsize=34, fontname='china-s')
    with pymupdf.open(stream=text_pdf.tobytes(), filetype='pdf') as document:
        assert expected in ''.join(document[0].get_text().split())
        scan = scanned_pdf.new_page(width=500, height=220)
        scan.insert_image(scan.rect, pixmap=document[0].get_pixmap())
    assert not scan.get_text().strip()
    png = scan.get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csGRAY).tobytes('png')
    ocr = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', 'chi_sim+eng'],
                         input=png, capture_output=True, check=True, timeout=8)
    assert expected in ''.join(ocr.stdout.decode('utf-8').split())
PY
dc run --rm --no-deps api python -m alembic upgrade head
dc run --rm --no-deps api python -m alembic check
initialization=$(dc run --rm --no-deps api python -m app.seed --quiet)
[[ $initialization != *'CI-only-Password-2026!'* ]]
dc run --rm --no-deps web -t
dc up -d --wait --wait-timeout 120
curl --fail --silent http://127.0.0.1:18080/health/ready
for version_path in /health/version /version.json; do
  curl --fail --silent -D /tmp/yanshi-version-headers "http://127.0.0.1:18080$version_path" \
    | python3 -c 'import json, sys; assert json.load(sys.stdin) == {"source_sha": sys.argv[1]}' "$source_revision"
  grep -qi 'Cache-Control: no-store' /tmp/yanshi-version-headers
done
curl --fail --silent -D /tmp/yanshi-headers http://127.0.0.1:18080/rooms/1 -o /tmp/yanshi-index
grep -qi 'X-Content-Type-Options: nosniff' /tmp/yanshi-headers
grep -qi 'X-Frame-Options: DENY' /tmp/yanshi-headers
grep -qi 'Cache-Control: no-cache' /tmp/yanshi-headers
grep -q '<html' /tmp/yanshi-index
[[ $(curl --silent -o /dev/null -w '%{http_code}' http://127.0.0.1:18080/assets/missing-ci.js) == 404 ]]
curl --fail --silent -D /tmp/yanshi-sw-headers http://127.0.0.1:18080/sw.js -o /dev/null
grep -qi 'Cache-Control: no-cache' /tmp/yanshi-sw-headers
curl --fail --silent -D /tmp/yanshi-login-headers -H 'Content-Type: application/json' \
  -d '{"email":"123456@qq.com","password":"CI-only-Password-2026!"}' \
  http://127.0.0.1:18080/api/v1/auth/login > /tmp/yanshi-login.json
grep -qi 'Set-Cookie:.*HttpOnly' /tmp/yanshi-login-headers
grep -qi 'Set-Cookie:.*Secure' /tmp/yanshi-login-headers
[[ $(curl --silent -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' \
  -d '{"email":"123456@qq.com","scene":"login"}' http://127.0.0.1:18080/api/v1/auth/email-code) == 403 ]]
dc exec -T api python scripts/backup.py --output /var/lib/yanshi/backups --verify-restore
dc restart api
for attempt in $(seq 1 30); do
  if curl --fail --silent http://127.0.0.1:18080/health/ready; then break; fi
  sleep 2
done
curl --fail --silent http://127.0.0.1:18080/health/ready
echo 'Container migration, proxy, headers, authentication, restart and backup smoke passed'
