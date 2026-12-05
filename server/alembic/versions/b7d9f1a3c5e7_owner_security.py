"""Add isolated Owner identities, sessions and security receipts; preserve all user data."""
from alembic import op
import sqlalchemy as sa

revision = 'b7d9f1a3c5e7'
down_revision = 'a6c8e0f2b4d6'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('admin_principals',
        sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('username', sa.String(80), nullable=False, unique=True),
        sa.Column('password_hash', sa.String(128), nullable=False),
        sa.Column('totp_cipher', sa.Text(), nullable=False),
        sa.Column('last_totp_counter', sa.Integer(), nullable=False),
        sa.Column('credential_version', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False))
    op.create_table('admin_sessions',
        sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('principal_id', sa.String(32), sa.ForeignKey('admin_principals.id'), nullable=False),
        sa.Column('token_digest', sa.String(64), unique=True, nullable=False),
        sa.Column('credential_version', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('mfa_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('revoked_at', sa.DateTime()),
        sa.Column('device_label', sa.String(120), nullable=False))
    op.create_index('ix_admin_sessions_principal_id','admin_sessions',['principal_id'])
    op.create_table('admin_security_events',
        sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('principal_id', sa.String(32), sa.ForeignKey('admin_principals.id'), nullable=False),
        sa.Column('action', sa.String(80), nullable=False),
        sa.Column('session_id', sa.String(32)),
        sa.Column('created_at', sa.DateTime(), nullable=False))
    op.create_index('ix_admin_security_events_principal_id','admin_security_events',['principal_id'])


def downgrade():
    # A code rollback must retain independent identities, revocations and receipts.
    # Empty isolated-schema tests can remove tables; enrolled deployments cannot.
    connection = op.get_bind()
    if connection.execute(sa.text('SELECT COUNT(*) FROM admin_principals')).scalar():
        raise RuntimeError('已有 Owner 身份，拒绝删除安全记录；请保留 schema 并回退代码')
    op.drop_index('ix_admin_security_events_principal_id',table_name='admin_security_events')
    op.drop_table('admin_security_events')
    op.drop_index('ix_admin_sessions_principal_id',table_name='admin_sessions')
    op.drop_table('admin_sessions')
    op.drop_table('admin_principals')
