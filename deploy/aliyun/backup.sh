#!/usr/bin/env bash
# 每日备份：只备份 SQLite/数据库与本地附件；七牛远端另做对象备份。
set -Eeuo pipefail
umask 077
[[ $(id -u) == 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
[[ -r /etc/yanshi/release.env && -f /opt/yanshi/compose.yaml ]] || {
  echo 'Missing release.env or compose.yaml.' >&2
  exit 1
}
install -d -o 10001 -g 10001 -m 0700 /var/backups/yanshi
exec 9>/var/lock/yanshi-deploy.lock
flock -w 120 9
docker compose --env-file /etc/yanshi/release.env -p yanshi -f /opt/yanshi/compose.yaml \
  run --rm --no-deps -v /var/backups/yanshi:/backup api \
  python scripts/backup.py --output /backup --keep 14
# 本脚本只生成服务器本地备份；请另行配置 OSS/异地下载和监控。
