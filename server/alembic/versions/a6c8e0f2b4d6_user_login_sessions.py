"""Track logical login sessions without rewriting legacy users or refresh tokens."""
from alembic import op
import sqlalchemy as sa

revision = 'a6c8e0f2b4d6'
down_revision = '68fa3d9f4664'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('user_sessions',
        sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('session_key', sa.String(48), nullable=False),
        sa.Column('token_version', sa.Integer(), nullable=False),
        sa.Column('device_label', sa.String(80), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('refreshed_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('revoked_at', sa.DateTime()),
        sa.UniqueConstraint('session_key', name='uq_user_sessions_session_key'))
    op.create_index('ix_user_sessions_user_id', 'user_sessions', ['user_id'])


def downgrade():
    op.drop_index('ix_user_sessions_user_id', table_name='user_sessions')
    op.drop_table('user_sessions')
