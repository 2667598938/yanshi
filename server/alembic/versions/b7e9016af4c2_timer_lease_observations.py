"""Private prospective closed-lease observations only; no historical backfill."""

import sqlalchemy as sa

from alembic import op

revision = "b7e9016af4c2"
down_revision = "e17a2c90bd63"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "timer_lease_observations",
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("session_id", sa.String(100), primary_key=True),
        sa.Column("generation", sa.String(36), primary_key=True),
        sa.Column("first_ms", sa.BigInteger(), nullable=False),
        sa.Column("last_ms", sa.BigInteger(), nullable=False),
        sa.Column("released_ms", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "first_ms < last_ms AND last_ms <= released_ms", name="ck_timer_obs_order"
        ),
        sa.CheckConstraint("released_ms - first_ms <= 10800000", name="ck_timer_obs_span"),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM timer_lease_observations")):
        raise RuntimeError("Lease observations exist: retain schema")
    op.drop_table("timer_lease_observations")
