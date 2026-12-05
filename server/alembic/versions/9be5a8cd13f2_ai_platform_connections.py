"""Platform-owned AI connections. Existing user settings stay in user_ai_keys."""
from alembic import op
import sqlalchemy as sa


revision = '9be5a8cd13f2'
down_revision = '68fa3d9f4664'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'ai_platform_connections',
        sa.Column('connection_id', sa.String(36), primary_key=True),
        sa.Column('provider_id', sa.String(32), nullable=False),
        sa.Column('endpoint', sa.String(512), nullable=False),
        sa.Column('display_name', sa.String(80), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('revision', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('credential_version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('key_cipher', sa.Text(), nullable=False),
        sa.Column('key_mask', sa.String(40), nullable=False),
        sa.Column('key_fingerprint', sa.String(24), nullable=False),
        sa.Column('health_status', sa.String(24), nullable=False, server_default='untested'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint('revision >= 1', name='ck_ai_platform_connections_revision'),
        sa.CheckConstraint('credential_version >= 1', name='ck_ai_platform_connections_credential_version'),
    )


def downgrade():
    op.drop_table('ai_platform_connections')
