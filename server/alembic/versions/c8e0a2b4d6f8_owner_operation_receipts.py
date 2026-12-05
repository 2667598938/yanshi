"""Link independent Owner receipts to existing business audits, preserving user actors."""
from alembic import op
import sqlalchemy as sa

revision='c8e0a2b4d6f8'
down_revision='b7d9f1a3c5e7'
branch_labels=None
depends_on=None


def upgrade():
    with op.batch_alter_table('admin_security_events') as batch:
        batch.add_column(sa.Column('audit_log_id',sa.Integer(),nullable=True))
        batch.create_foreign_key('fk_owner_event_business_audit','audit_logs',['audit_log_id'],['id'])


def downgrade():
    if op.get_bind().execute(sa.text('SELECT COUNT(*) FROM admin_principals')).scalar():
        raise RuntimeError('已有 Owner 身份，拒绝删除运营回执关联；请保留 schema 并回退代码')
    with op.batch_alter_table('admin_security_events') as batch:
        batch.drop_constraint('fk_owner_event_business_audit',type_='foreignkey')
        batch.drop_column('audit_log_id')
