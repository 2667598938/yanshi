"""Store administrator-imported supplier statement lines."""

import sqlalchemy as sa
from alembic import op

revision = '4baf2091de76'
down_revision = '7d91c2fa864b'
branch_labels = None
depends_on = None


def upgrade():
    op.create_index('ix_ai_platform_attempts_provider_request', 'ai_platform_attempts',
                    ['connection_id', 'provider_request_id'])
    op.create_table(
        'ai_platform_statement_entries',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('connection_id', sa.String(36), sa.ForeignKey('ai_platform_connections.id'), nullable=False),
        sa.Column('attempt_id', sa.Integer, sa.ForeignKey('ai_platform_attempts.id'), unique=True),
        sa.Column('statement_ref', sa.String(128), nullable=False),
        sa.Column('line_ref', sa.String(128), nullable=False),
        sa.Column('provider_request_id', sa.String(128), nullable=False),
        sa.Column('currency', sa.String(3), nullable=False),
        sa.Column('amount_minor', sa.BigInteger, nullable=False),
        sa.Column('status', sa.String(24), nullable=False),
        sa.Column('actor_id', sa.Integer, nullable=False),
        sa.Column('created_at', sa.DateTime, nullable=False),
        sa.UniqueConstraint('connection_id', 'statement_ref', 'line_ref'),
    )


def downgrade():
    op.drop_table('ai_platform_statement_entries')
    op.drop_index('ix_ai_platform_attempts_provider_request', table_name='ai_platform_attempts')
