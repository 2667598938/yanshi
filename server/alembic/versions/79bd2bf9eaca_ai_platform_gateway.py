"""Add platform AI connections, capability registry and administrator observations."""

from alembic import op
import sqlalchemy as sa

revision = "79bd2bf9eaca"
down_revision = "68fa3d9f4664"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('ai_platform_audit',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=False),
        sa.Column('action', sa.String(length=32), nullable=False),
        sa.Column('resource_id', sa.String(length=36), nullable=False),
        sa.Column('changes', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('ai_platform_connections',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('protocol', sa.String(length=24), nullable=False),
        sa.Column('base_url', sa.String(length=350), nullable=False),
        sa.Column('key_cipher', sa.Text(), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('ai_platform_models',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('connection_id', sa.String(length=36), nullable=False),
        sa.Column('provider_model_id', sa.String(length=200), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('capabilities', sa.JSON(), nullable=False),
        sa.Column('verified_capabilities', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('access', sa.String(length=16), nullable=False),
        sa.Column('supplier_rates', sa.JSON(), nullable=True),
        sa.Column('probe_max_cost_minor', sa.BigInteger(), nullable=True),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['connection_id'], ['ai_platform_connections.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('connection_id', 'provider_model_id')
    )
    op.create_table('ai_platform_attempts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('connection_id', sa.String(length=36), nullable=False),
        sa.Column('model_id', sa.String(length=36), nullable=True),
        sa.Column('actor_id', sa.Integer(), nullable=False),
        sa.Column('capability', sa.String(length=16), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('usage_quality', sa.String(length=12), nullable=False),
        sa.Column('input_tokens', sa.Integer(), nullable=True),
        sa.Column('output_tokens', sa.Integer(), nullable=True),
        sa.Column('provider_request_id', sa.String(length=128), nullable=True),
        sa.Column('latency_ms', sa.Integer(), nullable=True),
        sa.Column('cost_minor', sa.BigInteger(), nullable=True),
        sa.Column('currency', sa.String(length=3), nullable=True),
        sa.Column('estimated_cost_minor', sa.BigInteger(), nullable=True),
        sa.Column('supplier_rates', sa.JSON(), nullable=True),
        sa.Column('reserved_cost_minor', sa.BigInteger(), nullable=False),
        sa.Column('reserved_currency', sa.String(length=3), nullable=False),
        sa.Column('error', sa.String(length=32), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['connection_id'], ['ai_platform_connections.id'], ),
        sa.ForeignKeyConstraint(['model_id'], ['ai_platform_models.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_ai_platform_attempts_created_at', 'ai_platform_attempts', ['created_at'], unique=False)
    op.create_index(op.f('ix_ai_platform_attempts_model_id'), 'ai_platform_attempts', ['model_id'], unique=False)
    op.create_table('ai_platform_model_grants',
        sa.Column('model_id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['model_id'], ['ai_platform_models.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('model_id', 'user_id')
    )
    op.create_index(op.f('ix_ai_platform_model_grants_user_id'), 'ai_platform_model_grants', ['user_id'], unique=False)
    op.create_table('ai_platform_routing',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('default_model_id', sa.String(length=36), nullable=True),
        sa.Column('fallback_model_id', sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(['default_model_id'], ['ai_platform_models.id'], ),
        sa.ForeignKeyConstraint(['fallback_model_id'], ['ai_platform_models.id'], ),
        sa.PrimaryKeyConstraint('id')
    )


def downgrade():
    op.drop_table('ai_platform_routing')
    op.drop_index(op.f('ix_ai_platform_model_grants_user_id'), table_name='ai_platform_model_grants')
    op.drop_table('ai_platform_model_grants')
    op.drop_index(op.f('ix_ai_platform_attempts_model_id'), table_name='ai_platform_attempts')
    op.drop_index('ix_ai_platform_attempts_created_at', table_name='ai_platform_attempts')
    op.drop_table('ai_platform_attempts')
    op.drop_table('ai_platform_models')
    op.drop_table('ai_platform_connections')
    op.drop_table('ai_platform_audit')
