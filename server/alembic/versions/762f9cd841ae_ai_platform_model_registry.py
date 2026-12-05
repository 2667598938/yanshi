"""Keep platform model discovery and verification evidence separate."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import VARCHAR


revision = '762f9cd841ae'
down_revision = '9be5a8cd13f2'
branch_labels = None
depends_on = None


def upgrade():
    for name, column_type in (
        ('catalog_attempt_us', sa.BigInteger()), ('catalog_success_us', sa.BigInteger()),
        ('catalog_credential_version', sa.Integer()), ('catalog_success_at', sa.DateTime()),
        ('catalog_failure_at', sa.DateTime()), ('catalog_error_code', sa.String(32)),
    ):
        op.add_column('ai_platform_connections', sa.Column(name, column_type, nullable=True))
    op.create_table(
        'ai_platform_models',
        sa.Column('connection_id', sa.String(36), sa.ForeignKey('ai_platform_connections.connection_id'), primary_key=True),
        sa.Column('upstream_model_id', sa.String(200).with_variant(VARCHAR(200, collation='utf8mb4_bin'), 'mysql'), primary_key=True),
        sa.Column('upstream_version', sa.String(128).with_variant(VARCHAR(128, collation='utf8mb4_bin'), 'mysql'), primary_key=True),
        sa.Column('state', sa.String(16), nullable=False, server_default='discovered'),
        sa.Column('declared_capabilities', sa.JSON(), nullable=False),
        sa.Column('verified_capabilities', sa.JSON(), nullable=False),
        sa.Column('context_limit', sa.Integer(), nullable=True),
        sa.Column('last_seen_us', sa.BigInteger(), nullable=False),
        sa.Column('last_seen_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint("state in ('discovered','verified','published','degraded','disabled','retired')",
                           name='ck_ai_platform_models_state'),
        sa.CheckConstraint('context_limit is null or context_limit > 0', name='ck_ai_platform_models_context_limit'),
    )


def downgrade():
    op.drop_table('ai_platform_models')
    for name in ('catalog_error_code', 'catalog_failure_at', 'catalog_success_at',
                 'catalog_credential_version', 'catalog_success_us', 'catalog_attempt_us'):
        op.drop_column('ai_platform_connections', name)
