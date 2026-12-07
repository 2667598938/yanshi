"""Add isolated AI wallet buckets, durable reservations and ledger events."""

from alembic import op
import sqlalchemy as sa

revision = 'd32f84a741e6'
down_revision = 'f0a519c7d2b3'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'ai_wallet_buckets',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('grant_key', sa.String(80), nullable=False),
        sa.Column('available', sa.BigInteger, nullable=False),
        sa.Column('reserved', sa.BigInteger, nullable=False),
        sa.Column('expires_at', sa.DateTime, nullable=False),
        sa.UniqueConstraint('user_id', 'grant_key'),
        sa.CheckConstraint('available >= 0 AND reserved >= 0', name='ck_ai_wallet_bucket_nonnegative'),
    )
    op.create_index('ix_ai_wallet_buckets_user_id', 'ai_wallet_buckets', ['user_id'])
    op.create_table(
        'ai_wallet_runs',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('model_id', sa.String(36), sa.ForeignKey('ai_platform_models.id'), nullable=False),
        sa.Column('message_id', sa.Integer, sa.ForeignKey('ai_messages.id', ondelete='SET NULL'), unique=True),
        sa.Column('request_key', sa.String(80), nullable=False),
        sa.Column('request_hash', sa.String(64), nullable=False),
        sa.Column('policy', sa.JSON, nullable=False),
        sa.Column('allocation', sa.JSON, nullable=False),
        sa.Column('quoted_max', sa.BigInteger, nullable=False),
        sa.Column('debited', sa.BigInteger, nullable=False),
        sa.Column('state', sa.String(16), nullable=False),
        sa.Column('reason', sa.String(32)),
        sa.Column('expires_at', sa.DateTime, nullable=False),
        sa.Column('input_tokens', sa.Integer),
        sa.Column('output_tokens', sa.Integer),
        sa.Column('created_at', sa.DateTime, nullable=False),
        sa.Column('dispatched_at', sa.DateTime),
        sa.Column('finished_at', sa.DateTime),
        sa.UniqueConstraint('user_id', 'request_key'),
        sa.CheckConstraint('debited >= 0 AND debited <= quoted_max', name='ck_ai_wallet_run_quote'),
    )
    op.create_index('ix_ai_wallet_runs_state_expiry', 'ai_wallet_runs', ['state', 'expires_at'])
    op.create_table(
        'ai_wallet_events',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('bucket_id', sa.Integer, sa.ForeignKey('ai_wallet_buckets.id'), nullable=False),
        sa.Column('run_id', sa.String(36), sa.ForeignKey('ai_wallet_runs.id')),
        sa.Column('actor_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('kind', sa.String(12), nullable=False),
        sa.Column('available_delta', sa.BigInteger, nullable=False),
        sa.Column('reserved_delta', sa.BigInteger, nullable=False),
        sa.Column('created_at', sa.DateTime, nullable=False),
        sa.UniqueConstraint('run_id', 'bucket_id', 'kind'),
    )
    op.create_index('ix_ai_wallet_events_bucket_id', 'ai_wallet_events', ['bucket_id'])


def downgrade():
    op.drop_table('ai_wallet_events')
    op.drop_table('ai_wallet_runs')
    op.drop_table('ai_wallet_buckets')
