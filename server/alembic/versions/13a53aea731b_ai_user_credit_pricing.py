"""Store draft and published user credit rates per model."""
import sqlalchemy as sa
from alembic import op

revision = '13a53aea731b'
down_revision = '4baf2091de76'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('ai_platform_models', sa.Column('user_credit_pricing', sa.JSON(), nullable=True))


def downgrade():
    op.drop_column('ai_platform_models', 'user_credit_pricing')
