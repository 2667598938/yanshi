#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
mode=migration
if [[ "${1:-}" == "--runtime" || "${1:-}" == "--browser" || "${1:-}" == "--wallet" ]]; then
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
if [[ "$mode" == wallet ]]; then
    database=yanshi_ai_quotas_synthetic
elif [[ "$mode" != migration ]]; then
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
    # Room fixtures clone the migrated template instead of repairing it via create_all.
    DATABASE_URL="postgresql+psycopg://fixture@/$database?host=$socket_dir" python -m alembic upgrade head
    if [[ "$mode" == wallet ]]; then
        # The quota fixture checks this database name and socket. Wallet tests
        # create and drop an isolated schema per case inside the same container.
        export YANSHI_TEST_POSTGRES_URL="postgresql+psycopg://fixture@/$database?host=$socket_dir"
        export AI_WALLET_TEST_DATABASE_URL="$YANSHI_TEST_POSTGRES_URL"
        python -m pytest -q \
            app/tests/test_ai_free_quota_postgres.py \
            app/tests/test_ai_dispatch_clock.py::test_postgres_worker_waiting_on_configuration_cannot_dispatch_yesterdays_hold \
            app/tests/test_ai_wallet_statement_regression.py::test_postgres_cancellation_and_late_reference_use_the_same_lock_order \
            app/tests/test_wallet_release_races.py::test_postgres_cancel_waiting_for_wallet_lock_crosses_gift_deadline \
            "$@"
        exit 0
    fi
    export YANSHI_TEST_ROOM_SOCKET="$socket_dir"
    if [[ "$mode" == browser ]]; then
        # Exercise attachment row locks and cleanup on the migrated database
        # used by the cross-device image tests, in separate disposable copies.
        python -m pytest -q app/tests/postgres_room_browser_check.py \
            app/tests/account_restore_browser_check.py \
            app/tests/profile_goal_browser_check.py \
            app/tests/guest_timer_browser_check.py \
            app/tests/legacy_discount_browser_check.py \
            app/tests/campaign_images_browser_check.py \
            app/tests/mistake_reasons_browser_check.py \
            app/tests/test_13456_features.py::test_help_html_is_sanitized_and_versions_keep_format \
            app/tests/test_13456_features.py::test_notice_html_sanitized_and_message_plain_text \
            app/tests/test_13456_features.py::test_published_help_search_with_or_without_fts \
            app/tests/test_help.py::test_search_filters_before_limiting_and_ranks_matches \
            app/tests/test_current_workflows.py::test_resource_review_snapshot_note_and_cas \
            app/tests/test_global_audit.py::test_resource_search_filters_before_limit_and_uses_approved_version \
            app/tests/test_global_audit.py::test_resource_search_quarantines_invalid_snapshots \
            app/tests/test_global_audit.py::test_resource_search_excludes_ambiguous_snapshot_from_favorites \
            app/tests/test_mistake_pending.py \
            app/tests/test_room_transfer_readback.py \
            app/tests/test_attachment_loopback.py \
            app/tests/test_attachment_recovery.py::test_recover_object_after_exit_before_commit \
            app/tests/test_attachment_recovery.py::test_upload_shutdown_failure_preserves_intent_and_retry \
            app/tests/test_attachment_retention.py::test_cross_owner_legacy_references_and_restore \
            app/tests/test_attachment_retention.py::test_help_revision_commits_while_upload_waits_for_image \
            app/tests/test_attachment_retention.py::test_shared_content_rejects_private_or_missing_images \
            app/tests/test_attachment_retention.py::test_business_references_survive_cleanup \
            app/tests/test_attachment_retention.py::test_reclaim_only_confirmed_images_still_unreferenced \
            app/tests/test_attachment_retention.py::test_campaign_images_require_shared_assets \
            app/tests/test_attachment_retention.py::test_published_campaign_hides_legacy_images_without_changing_ownership \
            app/tests/test_attachment_retention.py::test_legacy_campaign_images_survive_cleanup_until_replaced \
            app/tests/test_attachment_retention.py::test_reclaim_storage_failure_retains_charged_tombstone_for_retry \
            app/tests/test_attachment_retention.py::test_audit_rollback_cannot_remove_live_bytes \
            app/tests/test_attachment_retention.py::test_proof_reference_committing_while_delete_waits \
            app/tests/test_attachment_retention.py::test_school_ticket_and_learning_images_share_one_retention_rule \
            app/tests/test_attachment_retention.py::test_interrupted_purge_rejects_late_reference_until_maintenance \
            app/tests/test_attachment_retention.py::test_avatar_rotation_keeps_existing_ticket_reference \
            "$@"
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
