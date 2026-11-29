"""P5: resources add is_premium / premium_requested for premium materials."""
from alembic import op
import sqlalchemy as sa
revision = 'c5d6e7f8a9b0'
down_revision = 'b7e2f9a1c4d8'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('resources') as batch:
        batch.add_column(sa.Column('is_premium', sa.Boolean(), server_default='0', nullable=False))
        batch.add_column(sa.Column('premium_requested', sa.Boolean(), server_default='0', nullable=False))


def downgrade():
    with op.batch_alter_table('resources') as batch:
        batch.drop_column('premium_requested')
        batch.drop_column('is_premium')
