"""Join the module and supplier lines without renumbering installed revisions."""

import sqlalchemy as sa
from alembic import op

revision = "97caf23e814d"
down_revision = ("ce46b8a31d72", "b31a4d8e76c2")
branch_labels = None
depends_on = None


def upgrade():
    # Both histories shipped 51db6b2c73a8, but the supplier line branched
    # directly off e3f4a5b6c7d8. Alembic thus considers these seven ancestors
    # installed even on a supplier-only DB. Never stamp over missing DDL.
    inspector = sa.inspect(op.get_bind())
    scores = {c["name"] for c in inspector.get_columns("v3_paper_scores")}
    markers = (
        inspector.has_table("room_transfers"),
        "total_score" in scores,
        "mock_session_id" in scores,
        "share_grant" in {c["name"] for c in inspector.get_columns("room_members")},
        inspector.has_table("vip_adjustment_receipts"),
    )
    if not any(markers):
        script = op.get_context().script
        for rev in (
            "adc0e2b6d419",
            "d14e9c238af6",
            "ea2c9bd047d1",
            "c5f0312de7b9",
            "d61c7a930ef2",
            "f9a2c807d145",
            "ab56cf0a8d23",
        ):
            script.get_revision(rev).module.upgrade()
    elif not all(markers):
        raise RuntimeError("迁移 51db6b2c73a8 的前置结构不完整，请核对原库版本")
    # Null preserves historical fixed-day contracts. Never infer an anchor
    # from a February end date.
    op.add_column("membership_terms", sa.Column("anchor_day", sa.Integer()))


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT 1 FROM membership_terms WHERE anchor_day IS NOT NULL LIMIT 1")
    ):
        raise RuntimeError("已有公历会员期，不能丢失续费锚日")
    op.drop_column("membership_terms", "anchor_day")
