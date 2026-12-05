"""Add optimistic model governance and an optional per-model access policy."""
from alembic import op
import sqlalchemy as sa


revision = '0c75b4a19f02'
down_revision = '762f9cd841ae'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'ai_owner_probe_daily',
        sa.Column('day', sa.String(10), primary_key=True),
        sa.Column('reserved_micros', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
    )
    op.add_column('ai_platform_models', sa.Column('revision', sa.Integer(), nullable=False, server_default='1'))
    op.add_column('ai_platform_models', sa.Column('access_policy', sa.JSON(), nullable=True))


def downgrade():
    op.drop_table('ai_owner_probe_daily')
    op.drop_column('ai_platform_models', 'access_policy')
    op.drop_column('ai_platform_models', 'revision')
