"""Add users.onboarding_state for the once-per-account onboarding guide."""
from alembic import op
import sqlalchemy as sa
revision = 'b7e2f9a1c4d8'
down_revision = 'd4f6a8b0c2e4'
branch_labels = None
depends_on = None

def upgrade():
    with op.batch_alter_table('users') as batch:
        # 与模型及同类列（target_school/exam_date）一致：可空、服务端默认 ''。
        batch.add_column(sa.Column('onboarding_state', sa.String(16), server_default=''))

def downgrade():
    with op.batch_alter_table('users') as batch:
        batch.drop_column('onboarding_state')
