"""Scope optional support creation intents to the authenticated owner."""
from alembic import op
import sqlalchemy as sa

revision = "e40b76fd213a"
down_revision = "c36fb0a518e4"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("support_tickets", sa.Column("client_intent", sa.String(36), nullable=True))
    op.create_index("uq_support_user_intent", "support_tickets", ["user_id", "client_intent"], unique=True)


def downgrade():
    op.drop_index("uq_support_user_intent", table_name="support_tickets")
    op.drop_column("support_tickets", "client_intent")
