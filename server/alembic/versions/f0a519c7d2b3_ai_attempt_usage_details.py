"""Preserve verified supplier usage details alongside aggregate tokens."""

from alembic import op
import sqlalchemy as sa


revision = 'f0a519c7d2b3'
down_revision = '79bd2bf9eaca'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('ai_platform_attempts', sa.Column('usage_details', sa.JSON(), nullable=False, server_default='{}'))


def downgrade():
    op.drop_column('ai_platform_attempts', 'usage_details')
