#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
socket_dir=$(mktemp -d /tmp/yanshi-postgres-migration.XXXXXX)
container=''
cleanup() {
    if [[ -n "$container" ]]; then
        docker stop --time 30 "$container" >/dev/null
        docker rm -v "$container" >/dev/null
        # 停止超时后可能残留套接字。只在本批容器已移除后清理两个已知文件。
        if [[ -S "$socket_dir/.s.PGSQL.5432" ]]; then
            unlink "$socket_dir/.s.PGSQL.5432"
        fi
        if [[ -f "$socket_dir/.s.PGSQL.5432.lock" ]]; then
            unlink "$socket_dir/.s.PGSQL.5432.lock"
        fi
    fi
    rmdir "$socket_dir"
}
trap cleanup EXIT

chmod 1777 "$socket_dir"
database=yanshi_migrations_synthetic
container=$(docker run -d --network none --label yanshi.scope=synthetic-migration-ci \
    -e POSTGRES_USER=fixture -e POSTGRES_DB="$database" -e POSTGRES_HOST_AUTH_METHOD=trust \
    -v "$socket_dir:/fixture-socket" \
    postgres@sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9 \
    -c unix_socket_directories=/var/run/postgresql,/fixture-socket)

ready=false
for attempt in {1..30}; do
    if docker exec "$container" pg_isready -h /fixture-socket -U fixture -d "$database" >/dev/null &&
       docker exec "$container" sh -c 'test "$(head -1 /var/lib/postgresql/data/postmaster.pid)" = 1'; then
        ready=true
        break
    fi
    sleep 2
done
if [[ "$ready" != true ]]; then
    docker logs "$container" >&2
    exit 1
fi

git rev-parse HEAD
docker exec "$container" psql -h /fixture-socket -XtA -U fixture -d "$database" -c 'SHOW server_version'
export YANSHI_TEST_POSTGRES_MIGRATION_URL="postgresql+psycopg://fixture@/$database?host=$socket_dir"
# Separate database for concurrent HTTP transactions. Never reuse the legacy fixture.
docker exec "$container" createdb -h /fixture-socket -U fixture yanshi_commerce_synthetic
export YANSHI_TEST_COMMERCE_URL="postgresql+psycopg://fixture@/yanshi_commerce_synthetic?host=$socket_dir"
# Use this same network-isolated server's pg_dump and pg_restore for study recovery.
export YANSHI_TEST_POSTGRES_CONTAINER="$container"
# Quota contention requires an empty migrated database, including on repeated runs.
docker exec "$container" createdb -h /fixture-socket -U fixture yanshi_ai_quotas_synthetic
export YANSHI_TEST_POSTGRES_URL="postgresql+psycopg://fixture@/yanshi_ai_quotas_synthetic?host=$socket_dir"
DATABASE_URL="$YANSHI_TEST_POSTGRES_URL" python -m alembic upgrade head
# 钱包夹具自行创建和清理独立 schema，仅连接本批可丢弃的本机套接字。
export AI_WALLET_TEST_DATABASE_URL="$YANSHI_TEST_COMMERCE_URL"
python -m pytest -q app/tests/postgres_room_migration_check.py app/tests/postgres_commerce_check.py \
    app/tests/postgres_operations_check.py app/tests/test_ai_free_quota_postgres.py \
    app/tests/test_ai_dispatch_clock.py::test_postgres_worker_waiting_on_configuration_cannot_dispatch_yesterdays_hold \
    app/tests/test_ai_wallet_statement_regression.py::test_postgres_cancellation_and_late_reference_use_the_same_lock_order \
    app/tests/test_wallet_release_races.py::test_postgres_cancel_waiting_for_wallet_lock_crosses_gift_deadline \
    app/tests/test_ai_supplier_budget.py::test_midnight_cancel_has_one_final_channel_and_no_credit_revival \
    app/tests/test_ai_isolated_wallet.py::test_wallet_reconciles_each_run_against_each_bucket \
    app/tests/test_ai_isolated_wallet.py::test_wallet_admin_reconciles_snapshots_against_events \
    app/tests/test_ai_isolated_wallet.py::test_wallet_sweeper_recovers_expired_reservation_and_bucket \
    app/tests/test_ai_isolated_wallet.py::test_wallet_provider_failure_releases_without_delivering "$@"
