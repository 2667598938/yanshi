"""Persist free AI token and supplier budget reservations."""

import sqlalchemy as sa
from alembic import op

revision = '24e81b6da207'
down_revision = '13a53aea731b'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'ai_free_reservations',
        sa.Column('run_id', sa.String(36), sa.ForeignKey('ai_wallet_runs.id'), primary_key=True),
        sa.Column('day', sa.String(10), nullable=False),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('connection_id', sa.String(36), sa.ForeignKey('ai_platform_connections.id'), nullable=False),
        sa.Column('model_id', sa.String(36), sa.ForeignKey('ai_platform_models.id'), nullable=False),
        sa.Column('currency', sa.String(3), nullable=False),
        sa.Column('token_ceiling', sa.Integer, nullable=False),
        sa.Column('cost_ceiling_minor', sa.BigInteger, nullable=False),
        sa.Column('actual_tokens', sa.Integer),
        sa.Column('state', sa.String(24), nullable=False),
    )
    for scope in ('user', 'connection', 'model'):
        op.create_index(f'ix_ai_free_reservations_day_{scope}', 'ai_free_reservations', ['day', f'{scope}_id'])


def downgrade():
    op.drop_table('ai_free_reservations')
