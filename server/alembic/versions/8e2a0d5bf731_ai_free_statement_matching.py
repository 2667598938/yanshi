"""Link supplier statement lines to free AI reservations."""

import sqlalchemy as sa
from alembic import op

revision = '8e2a0d5bf731'
down_revision = '24e81b6da207'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('ai_free_reservations', sa.Column('provider_request_id', sa.String(128)))
    op.create_index('ix_ai_free_reservations_provider_request', 'ai_free_reservations',
                    ['connection_id', 'provider_request_id'])
    with op.batch_alter_table('ai_platform_statement_entries') as batch:
        batch.add_column(sa.Column('free_run_id', sa.String(36)))
        batch.create_foreign_key('fk_ai_statement_free_run', 'ai_free_reservations', ['free_run_id'], ['run_id'])
        batch.create_unique_constraint('uq_ai_statement_free_run', ['free_run_id'])
        batch.create_check_constraint('ck_ai_statement_single_target', 'attempt_id IS NULL OR free_run_id IS NULL')


def downgrade():
    op.execute("UPDATE ai_platform_statement_entries SET status = 'unmatched' WHERE free_run_id IS NOT NULL")
    with op.batch_alter_table('ai_platform_statement_entries') as batch:
        batch.drop_constraint('ck_ai_statement_single_target', type_='check')
        batch.drop_constraint('uq_ai_statement_free_run', type_='unique')
        batch.drop_constraint('fk_ai_statement_free_run', type_='foreignkey')
        batch.drop_column('free_run_id')
    op.drop_index('ix_ai_free_reservations_provider_request', table_name='ai_free_reservations')
    op.drop_column('ai_free_reservations', 'provider_request_id')
