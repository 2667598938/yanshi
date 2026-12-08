"""targeted notices and message delivery link

Revision ID: d4e6f8a0b2c3
Revises: c3d5e7f9a1b2
Create Date: 2026-12-09 00:10:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd4e6f8a0b2c3'
down_revision: Union[str, None] = 'c3d5e7f9a1b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'notices',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=100), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('kind', sa.String(length=20), server_default='system', nullable=False),
        sa.Column('priority', sa.Integer(), server_default='0', nullable=False),
        sa.Column('audience', sa.String(length=16), server_default='all', nullable=False),
        sa.Column('audience_value', sa.JSON(), nullable=False),
        sa.Column('placements', sa.JSON(), nullable=False),
        sa.Column('image_key', sa.String(length=255), server_default='', nullable=False),
        sa.Column('link', sa.String(length=200), server_default='', nullable=False),
        sa.Column('button_label', sa.String(length=40), server_default='', nullable=False),
        sa.Column('status', sa.String(length=16), server_default='draft', nullable=False),
        sa.Column('starts_at', sa.DateTime(), nullable=True),
        sa.Column('ends_at', sa.DateTime(), nullable=True),
        sa.Column('pinned', sa.Integer(), server_default='0', nullable=False),
        sa.Column('force', sa.Integer(), server_default='0', nullable=False),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('published_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft','published','revoked')", name='ck_notice_status'
        ),
        sa.CheckConstraint(
            "audience IN ('all','user','vip','new_user')", name='ck_notice_audience'
        ),
        sa.CheckConstraint(
            "kind IN ('system','update','maintenance','urgent','security','marketing','benefit','support','custom')",
            name='ck_notice_kind',
        ),
        sa.CheckConstraint('priority >= 0', name='ck_notice_priority'),
        sa.CheckConstraint('version >= 1', name='ck_notice_version'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('notices', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_notices_status'), ['status'], unique=False)

    with op.batch_alter_table('messages', schema=None) as batch_op:
        batch_op.add_column(sa.Column('notice_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_messages_notice_id'), ['notice_id'], unique=False)
        batch_op.create_foreign_key('fk_messages_notice_id', 'notices', ['notice_id'], ['id'])


def downgrade() -> None:
    with op.batch_alter_table('messages', schema=None) as batch_op:
        batch_op.drop_constraint('fk_messages_notice_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_messages_notice_id'))
        batch_op.drop_column('notice_id')
    with op.batch_alter_table('notices', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_notices_status'))
    op.drop_table('notices')
