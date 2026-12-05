"""Persist explicitly verified current email without inferring legacy ownership."""
from alembic import op
import sqlalchemy as sa
revision='d9f1a3b5c7e9'
down_revision='c8e0a2b4d6f8'
branch_labels=None
depends_on=None


def upgrade():
    op.create_table('user_verified_emails',
        sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id'),primary_key=True),
        sa.Column('email',sa.String(254),nullable=False),
        sa.Column('verified_at',sa.DateTime(),nullable=False),
        sa.Column('token_version',sa.Integer(),nullable=False))


def downgrade():
    if op.get_bind().execute(sa.text('SELECT COUNT(*) FROM user_verified_emails')).scalar():
        raise RuntimeError('已有邮箱验证事实，拒绝删除；请保留 schema 并回退代码')
    # Stop before any DDL in a longer downgrade past the independent Owner guard.
    if op.get_bind().execute(sa.text('SELECT COUNT(*) FROM admin_principals')).scalar():
        raise RuntimeError('已有 Owner 身份，拒绝删除邮箱验证结构；请保留 schema 并回退代码')
    op.drop_table('user_verified_emails')
