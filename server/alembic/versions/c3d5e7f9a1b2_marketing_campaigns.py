"""marketing campaigns, claims, events and coupons

Revision ID: c3d5e7f9a1b2
Revises: 8f3a1c6d2e4b
Create Date: 2026-12-08 23:20:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3d5e7f9a1b2'
down_revision: Union[str, None] = '8f3a1c6d2e4b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'marketing_campaigns',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(length=48), nullable=False),
        sa.Column('activity_type', sa.String(length=32), server_default='custom', nullable=False),
        sa.Column('title', sa.String(length=100), nullable=False),
        sa.Column('subtitle', sa.String(length=200), server_default='', nullable=False),
        sa.Column('description', sa.Text(), server_default='', nullable=False),
        sa.Column('cover_key', sa.String(length=255), server_default='', nullable=False),
        sa.Column('banner_key', sa.String(length=255), server_default='', nullable=False),
        sa.Column('icon', sa.String(length=80), server_default='', nullable=False),
        sa.Column('status', sa.String(length=16), server_default='draft', nullable=False),
        sa.Column('starts_at', sa.DateTime(), nullable=True),
        sa.Column('ends_at', sa.DateTime(), nullable=True),
        sa.Column('audience', sa.String(length=16), server_default='all', nullable=False),
        sa.Column('audience_value', sa.JSON(), nullable=False),
        sa.Column('total_quota', sa.Integer(), server_default='0', nullable=False),
        sa.Column('per_user_limit', sa.Integer(), server_default='1', nullable=False),
        sa.Column('budget_cents', sa.Integer(), server_default='0', nullable=False),
        sa.Column('unit_cost_cents', sa.Integer(), server_default='0', nullable=False),
        sa.Column('reward_type', sa.String(length=24), server_default='manual', nullable=False),
        sa.Column('reward_value', sa.JSON(), nullable=False),
        sa.Column('reward_valid_days', sa.Integer(), server_default='30', nullable=False),
        sa.Column('auto_approve', sa.Integer(), server_default='0', nullable=False),
        sa.Column('stackable', sa.Integer(), server_default='0', nullable=False),
        sa.Column('priority', sa.Integer(), server_default='0', nullable=False),
        sa.Column('placements', sa.JSON(), nullable=False),
        sa.Column('cta_label', sa.String(length=40), server_default='立即参与', nullable=False),
        sa.Column('cta_url', sa.String(length=200), server_default='/activities', nullable=False),
        sa.Column('config', sa.JSON(), nullable=False),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft','published','paused','ended','archived')",
            name='ck_marketing_campaign_status',
        ),
        sa.CheckConstraint(
            "audience IN ('all','user','vip','new_user','segment')",
            name='ck_marketing_campaign_audience',
        ),
        sa.CheckConstraint(
            "reward_type IN ('membership_days','vip_trial','token_units','coupon','feature','manual')",
            name='ck_marketing_campaign_reward',
        ),
        sa.CheckConstraint('total_quota >= 0', name='ck_marketing_campaign_quota'),
        sa.CheckConstraint('per_user_limit >= 1', name='ck_marketing_campaign_user_limit'),
        sa.CheckConstraint('budget_cents >= 0', name='ck_marketing_campaign_budget'),
        sa.CheckConstraint('unit_cost_cents >= 0', name='ck_marketing_campaign_unit_cost'),
        sa.CheckConstraint('version >= 1', name='ck_marketing_campaign_version'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code', name='uq_marketing_campaign_code'),
    )
    with op.batch_alter_table('marketing_campaigns', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_marketing_campaigns_code'), ['code'], unique=False)
        batch_op.create_index(batch_op.f('ix_marketing_campaigns_status'), ['status'], unique=False)

    op.create_table(
        'marketing_coupons',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('campaign_id', sa.Integer(), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('code', sa.String(length=32), nullable=False),
        sa.Column('kind', sa.String(length=24), server_default='membership_days', nullable=False),
        sa.Column('value', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(length=16), server_default='active', nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=True),
        sa.Column('used_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('active','used','revoked','expired')", name='ck_marketing_coupon_status'
        ),
        sa.CheckConstraint(
            "kind IN ('membership_days','token_units','discount')", name='ck_marketing_coupon_kind'
        ),
        sa.ForeignKeyConstraint(['campaign_id'], ['marketing_campaigns.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code', name='uq_marketing_coupon_code'),
    )
    with op.batch_alter_table('marketing_coupons', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_marketing_coupons_code'), ['code'], unique=False)
        batch_op.create_index(batch_op.f('ix_marketing_coupons_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_marketing_coupons_user_id'), ['user_id'], unique=False)

    op.create_table(
        'marketing_claims',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('claim_no', sa.String(length=32), nullable=False),
        sa.Column('campaign_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=16), server_default='pending', nullable=False),
        sa.Column('idempotency_key', sa.String(length=64), nullable=False),
        sa.Column('reward_snapshot', sa.JSON(), nullable=False),
        sa.Column('cost_cents', sa.Integer(), server_default='0', nullable=False),
        sa.Column('coupon_id', sa.Integer(), nullable=True),
        sa.Column('note', sa.String(length=500), server_default='', nullable=False),
        sa.Column('reviewed_by', sa.Integer(), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(), nullable=True),
        sa.Column('granted_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','granted','rejected','revoked')", name='ck_marketing_claim_status'
        ),
        sa.CheckConstraint('cost_cents >= 0', name='ck_marketing_claim_cost'),
        sa.ForeignKeyConstraint(['campaign_id'], ['marketing_campaigns.id'], ),
        sa.ForeignKeyConstraint(['coupon_id'], ['marketing_coupons.id'], ),
        sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('claim_no', name='uq_marketing_claim_no'),
        sa.UniqueConstraint(
            'user_id', 'campaign_id', 'idempotency_key', name='uq_marketing_claim_idem'
        ),
    )
    with op.batch_alter_table('marketing_claims', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_marketing_claims_campaign_id'), ['campaign_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_marketing_claims_claim_no'), ['claim_no'], unique=False)
        batch_op.create_index(batch_op.f('ix_marketing_claims_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_marketing_claims_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_marketing_claims_user_id'), ['user_id'], unique=False)

    op.create_table(
        'marketing_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('campaign_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('event_key', sa.String(length=64), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('exposure','click','participate','reward')", name='ck_marketing_event_kind'
        ),
        sa.ForeignKeyConstraint(['campaign_id'], ['marketing_campaigns.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'campaign_id', 'user_id', 'kind', 'event_key', name='uq_marketing_event_once'
        ),
    )
    with op.batch_alter_table('marketing_events', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_marketing_events_campaign_id'), ['campaign_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_marketing_events_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_marketing_events_user_id'), ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_table('marketing_events')
    op.drop_table('marketing_claims')
    op.drop_table('marketing_coupons')
    op.drop_table('marketing_campaigns')
