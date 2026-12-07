"""Persist expiring AI wallet quotes and their accepted runs."""

import sqlalchemy as sa
from alembic import op

revision = '7d91c2fa864b'
down_revision = 'e18a650e2b47'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'ai_wallet_quotes',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('model_id', sa.String(36), sa.ForeignKey('ai_platform_models.id'), nullable=False),
        sa.Column('run_id', sa.String(36), sa.ForeignKey('ai_wallet_runs.id'), unique=True),
        sa.Column('request_hash', sa.String(64), nullable=False),
        sa.Column('context_hash', sa.String(64), nullable=False),
        sa.Column('policy', sa.JSON(), nullable=False),
        sa.Column('units', sa.BigInteger, nullable=False),
        sa.Column('expires_at', sa.DateTime, nullable=False),
    )
    op.create_index('ix_ai_wallet_quotes_expires_at', 'ai_wallet_quotes', ['expires_at'])


def downgrade():
    op.drop_table('ai_wallet_quotes')
