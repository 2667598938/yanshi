"""内置院校扩充到 12 所：schools.assets_pending + 已删内置院校登记表。"""
from alembic import op
import sqlalchemy as sa
revision = 'd4e5f6a7b8c9'
down_revision = 'c5d6e7f8a9b0'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('schools') as batch:
        batch.add_column(sa.Column('assets_pending', sa.Boolean(), nullable=False, server_default='0'))
    op.create_table(
        'deleted_builtin_schools',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), primary_key=True),
        sa.Column('key', sa.String(40), primary_key=True),
        sa.Column('deleted_at', sa.DateTime(), nullable=False),
    )


def downgrade():
    op.drop_table('deleted_builtin_schools')
    with op.batch_alter_table('schools') as batch:
        batch.drop_column('assets_pending')
