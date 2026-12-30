"""Reconcile supplier charges for wallet runs independently of user credits."""

import sqlalchemy as sa

from alembic import op

revision = "051e0f7d3c86"
down_revision = "6b2f53ce84bd"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ai_wallet_runs", sa.Column("provider_request_id", sa.String(128)))
    op.create_index(
        "ix_ai_wallet_runs_provider_request_id", "ai_wallet_runs", ["provider_request_id"]
    )
    with op.batch_alter_table("ai_platform_statement_entries") as batch:
        batch.add_column(sa.Column("wallet_run_id", sa.String(36)))
        batch.create_foreign_key(
            "fk_ai_statement_wallet_run", "ai_wallet_runs", ["wallet_run_id"], ["id"]
        )
        batch.create_unique_constraint("uq_ai_statement_wallet_run", ["wallet_run_id"])
        batch.create_check_constraint(
            "ck_ai_statement_wallet_target",
            "wallet_run_id IS NULL OR (attempt_id IS NULL AND free_run_id IS NULL)",
        )


def downgrade():
    # Keep the supplier lines and the audit history. Older versions cannot link wallet runs.
    op.execute(
        "UPDATE ai_platform_statement_entries SET status = 'unmatched' "
        "WHERE wallet_run_id IS NOT NULL OR status = 'currency_unverified'"
    )
    with op.batch_alter_table("ai_platform_statement_entries") as batch:
        batch.drop_constraint("ck_ai_statement_wallet_target", type_="check")
        batch.drop_constraint("uq_ai_statement_wallet_run", type_="unique")
        batch.drop_constraint("fk_ai_statement_wallet_run", type_="foreignkey")
        batch.drop_column("wallet_run_id")
    op.drop_index("ix_ai_wallet_runs_provider_request_id", table_name="ai_wallet_runs")
    op.drop_column("ai_wallet_runs", "provider_request_id")
