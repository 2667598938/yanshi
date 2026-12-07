"""Record the model the upstream names in a reply, next to the model that was requested."""

from alembic import op
import sqlalchemy as sa

revision = 'a1c7e3f5b9d2'
down_revision = '8e2a0d5bf731'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('ai_platform_attempts', sa.Column('served_model', sa.String(200), nullable=True))
    op.add_column('ai_wallet_runs', sa.Column('served_model', sa.String(200), nullable=True))


def downgrade():
    op.drop_column('ai_wallet_runs', 'served_model')
    op.drop_column('ai_platform_attempts', 'served_model')
