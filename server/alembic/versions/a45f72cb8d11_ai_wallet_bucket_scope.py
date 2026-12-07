"""Record the permitted use of isolated AI wallet buckets."""

import sqlalchemy as sa
from alembic import op

revision = 'a45f72cb8d11'
down_revision = 'd32f84a741e6'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('ai_wallet_buckets') as batch:
        batch.add_column(sa.Column('scope', sa.String(16), nullable=False, server_default='general'))
        batch.create_check_constraint('ck_ai_wallet_bucket_scope', "scope IN ('general', 'local_only')")


def downgrade():
    with op.batch_alter_table('ai_wallet_buckets') as batch:
        batch.drop_constraint('ck_ai_wallet_bucket_scope', type_='check')
        batch.drop_column('scope')
