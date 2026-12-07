"""Allow admins to store model supplier pricing drafts."""

import sqlalchemy as sa
from alembic import op

revision = 'e18a650e2b47'
down_revision = 'a45f72cb8d11'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('ai_platform_models', sa.Column('supplier_pricing_draft', sa.JSON(), nullable=True))


def downgrade():
    op.drop_column('ai_platform_models', 'supplier_pricing_draft')
