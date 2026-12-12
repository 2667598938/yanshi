"""Add isolated owner principals, action grants and hashed sessions. Never seed staff."""

import sqlalchemy as sa

from alembic import op

revision = "a4c2b8e01d73"
down_revision = "e3f4a5b6c7d8"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "owner_principals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("issuer", sa.String(180), nullable=False),
        sa.Column("subject", sa.String(180), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("auth_epoch", sa.Integer(), nullable=False),
        sa.UniqueConstraint("issuer", "subject", name="uq_owner_identity"),
    )
    op.create_table(
        "owner_sessions",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column(
            "principal_id", sa.String(36), sa.ForeignKey("owner_principals.id"), nullable=False
        ),
        sa.Column("auth_epoch", sa.Integer(), nullable=False),
        sa.Column("issued_at", sa.DateTime(), nullable=False),
        sa.Column("mfa_verified_at", sa.DateTime()),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime()),
    )
    op.create_index("ix_owner_sessions_principal_id", "owner_sessions", ["principal_id"])
    op.create_table(
        "owner_action_grants",
        sa.Column(
            "principal_id", sa.String(36), sa.ForeignKey("owner_principals.id"), primary_key=True
        ),
        sa.Column("action", sa.String(64), primary_key=True),
    )


def downgrade():
    # Do not discard staff history to roll back a release; an older app ignores these tables.
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM owner_principals")):
        raise RuntimeError("Owner data exists: retain schema and roll back the application only")
    op.drop_table("owner_action_grants")
    op.drop_table("owner_sessions")
    op.drop_table("owner_principals")
