"""operations contacts and manual orders

Revision ID: 8f3a1c6d2e4b
Revises: 2d66c502455e
Create Date: 2026-12-08 22:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '8f3a1c6d2e4b'
down_revision: Union[str, None] = '2d66c502455e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('commerce_products', schema=None) as batch_op:
        batch_op.add_column(sa.Column('original_price_cents', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('level', sa.String(length=24), server_default='vip', nullable=False))
        batch_op.add_column(sa.Column('badge', sa.String(length=40), server_default='', nullable=False))
        batch_op.add_column(sa.Column('perks', sa.JSON(), server_default='[]', nullable=False))
        batch_op.add_column(sa.Column('featured', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('purchase_limit_per_user', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('audience', sa.String(length=16), server_default='all', nullable=False))

    op.create_table('operation_contacts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('category', sa.String(length=32), server_default='official_customer', nullable=False),
        sa.Column('channel', sa.String(length=24), nullable=False),
        sa.Column('account', sa.String(length=200), server_default='', nullable=False),
        sa.Column('contact_name', sa.String(length=80), server_default='', nullable=False),
        sa.Column('icon', sa.String(length=80), server_default='', nullable=False),
        sa.Column('qr_key', sa.String(length=255), server_default='', nullable=False),
        sa.Column('note', sa.String(length=500), server_default='', nullable=False),
        sa.Column('service_hours', sa.String(length=120), server_default='', nullable=False),
        sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False),
        sa.Column('active', sa.Integer(), server_default='1', nullable=False),
        sa.Column('placements', sa.JSON(), nullable=False),
        sa.Column('audience', sa.String(length=8), server_default='all', nullable=False),
        sa.Column('starts_at', sa.DateTime(), nullable=True),
        sa.Column('ends_at', sa.DateTime(), nullable=True),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint("audience IN ('all', 'user', 'vip')", name='ck_operation_contact_audience'),
        sa.CheckConstraint("channel IN ('wechat','wechat_qr','qq','qq_qr','email','phone','group','group_qr','official_account','work_wechat','custom')", name='ck_operation_contact_channel'),
        sa.CheckConstraint('version >= 1', name='ck_operation_contact_version'),
        sa.PrimaryKeyConstraint('id')
    )

    op.create_table('commerce_manual_orders',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_no', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('product_snapshot', sa.JSON(), nullable=False),
        sa.Column('amount_cents', sa.Integer(), nullable=False),
        sa.Column('currency', sa.String(length=3), server_default='CNY', nullable=False),
        sa.Column('status', sa.String(length=24), server_default='awaiting_contact', nullable=False),
        sa.Column('source', sa.String(length=8), server_default='manual', nullable=False),
        sa.Column('idempotency_key', sa.String(length=64), nullable=True),
        sa.Column('contact_snapshot', sa.JSON(), nullable=False),
        sa.Column('buyer_note', sa.String(length=500), server_default='', nullable=False),
        sa.Column('proof_keys', sa.JSON(), nullable=False),
        sa.Column('proof_note', sa.String(length=500), server_default='', nullable=False),
        sa.Column('reviewer_id', sa.Integer(), nullable=True),
        sa.Column('review_note', sa.String(length=500), server_default='', nullable=False),
        sa.Column('confirmed_at', sa.DateTime(), nullable=True),
        sa.Column('fulfilled_at', sa.DateTime(), nullable=True),
        sa.Column('cancelled_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint("amount_cents >= 0", name='ck_commerce_manual_order_amount'),
        sa.CheckConstraint("source IN ('manual', 'gift')", name='ck_commerce_manual_order_source'),
        sa.CheckConstraint("status IN ('awaiting_contact','awaiting_payment','awaiting_review','confirmed','fulfilled','rejected','cancelled','closed','refunding','refunded')", name='ck_commerce_manual_order_status'),
        sa.ForeignKeyConstraint(['product_id'], ['commerce_products.id'], ),
        sa.ForeignKeyConstraint(['reviewer_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_no', name='uq_commerce_manual_order_no'),
        sa.UniqueConstraint('user_id', 'idempotency_key', name='uq_commerce_manual_order_idem')
    )
    with op.batch_alter_table('commerce_manual_orders', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_commerce_manual_orders_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_commerce_manual_orders_order_no'), ['order_no'], unique=False)
        batch_op.create_index(batch_op.f('ix_commerce_manual_orders_product_id'), ['product_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_commerce_manual_orders_user_id'), ['user_id'], unique=False)

    op.create_table('commerce_manual_ledger',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=False),
        sa.Column('account', sa.String(length=16), nullable=False),
        sa.Column('direction', sa.String(length=8), nullable=False),
        sa.Column('amount_cents', sa.Integer(), server_default='0', nullable=False),
        sa.Column('units', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('memo', sa.String(length=300), server_default='', nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint("account IN ('cash', 'membership', 'token')", name='ck_commerce_manual_ledger_account'),
        sa.CheckConstraint("direction IN ('debit', 'credit')", name='ck_commerce_manual_ledger_direction'),
        sa.ForeignKeyConstraint(['order_id'], ['commerce_manual_orders.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('commerce_manual_ledger', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_commerce_manual_ledger_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_commerce_manual_ledger_order_id'), ['order_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('commerce_manual_ledger', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_commerce_manual_ledger_order_id'))
        batch_op.drop_index(batch_op.f('ix_commerce_manual_ledger_created_at'))
    op.drop_table('commerce_manual_ledger')
    with op.batch_alter_table('commerce_manual_orders', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_commerce_manual_orders_user_id'))
        batch_op.drop_index(batch_op.f('ix_commerce_manual_orders_product_id'))
        batch_op.drop_index(batch_op.f('ix_commerce_manual_orders_order_no'))
        batch_op.drop_index(batch_op.f('ix_commerce_manual_orders_created_at'))
    op.drop_table('commerce_manual_orders')
    op.drop_table('operation_contacts')
    with op.batch_alter_table('commerce_products', schema=None) as batch_op:
        batch_op.drop_column('audience')
        batch_op.drop_column('purchase_limit_per_user')
        batch_op.drop_column('featured')
        batch_op.drop_column('perks')
        batch_op.drop_column('badge')
        batch_op.drop_column('level')
        batch_op.drop_column('original_price_cents')
