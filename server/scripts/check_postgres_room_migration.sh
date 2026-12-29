#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
mode=migration
if [[ "${1:-}" == "--runtime" || "${1:-}" == "--browser" ]]; then
    mode=${1#--}
    shift
fi
unset YANSHI_TEST_ROOM_SOCKET
export COMMERCE_ONLINE_ENABLED=false
socket_dir=$(mktemp -d /tmp/yanshi-postgres-migration.XXXXXX)
container=''
cleanup() {
    if [[ -n "$container" ]]; then
        # A full runtime suite has many database copies to checkpoint.
        docker stop --time 90 "$container" >/dev/null
        docker rm -v "$container" >/dev/null
        # A forced shutdown can leave these two files in our bind mount.
        for file in "$socket_dir/.s.PGSQL.5432" "$socket_dir/.s.PGSQL.5432.lock"; do
            if [[ -e "$file" ]]; then
                unlink "$file"
            fi
        done
    fi
    rmdir "$socket_dir"
}
trap cleanup EXIT

chmod 1777 "$socket_dir"
database=yanshi_migrations_synthetic
if [[ "$mode" != migration ]]; then
    database=yanshi_room_runtime_template
fi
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
if [[ "$mode" != migration ]]; then
    # Migrate a pristine database once. Every test uses a separate copy and
    # cannot silently repair missing tables with SQLAlchemy create_all.
    DATABASE_URL="postgresql+psycopg://fixture@/$database?host=$socket_dir" python -m alembic upgrade head
    export YANSHI_TEST_ROOM_SOCKET="$socket_dir"
    if [[ "$mode" == browser ]]; then
        python -m pytest -q app/tests/postgres_room_browser_check.py "$@"
        exit 0
    fi
    python -m pytest -q \
        app/tests/test_room.py \
        app/tests/test_rooms.py \
        app/tests/test_room_boundaries.py \
        app/tests/test_room_seats.py \
        app/tests/test_room_type_update.py \
        app/tests/test_room_position_epoch.py \
        app/tests/test_room_scopes.py \
        app/tests/test_room_device_presence_projection.py \
        app/tests/test_admin_overview_scope.py \
        app/tests/test_room_sharing.py \
        "$@"
    exit 0
fi
export YANSHI_TEST_POSTGRES_MIGRATION_URL="postgresql+psycopg://fixture@/$database?host=$socket_dir"
python -m pytest -q app/tests/postgres_room_migration_check.py "$@"
