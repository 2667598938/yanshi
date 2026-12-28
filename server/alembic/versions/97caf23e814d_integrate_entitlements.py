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
    db = op.get_bind()
    if db.scalar(sa.text("SELECT 1 FROM commerce_refunds WHERE held_units <> 0 LIMIT 1")):
        # A #299 refund hold is not an AI run. Never release it automatically or
        # let a #244 refund workflow spend it a second time.
        raise RuntimeError("原渠道退款额度仍有冻结，请先在原版本核对并结清")
    inspector = sa.inspect(db)
    scores = {c["name"] for c in inspector.get_columns("v3_paper_scores")}
    members = {c["name"] for c in inspector.get_columns("room_members")}
    markers = [
        inspector.has_table("room_transfers"),
        *[
            name in scores
            for name in (
                "total_score",
                "elapsed_min",
                "weak_point",
                "error_reason",
                "mock_session_id",
            )
        ],
        any(
            index["name"] == "uq_v3_paper_mock_session"
            and index["unique"]
            and index["column_names"] == ["user_id", "mock_session_id"]
            for index in inspector.get_indexes("v3_paper_scores")
        ),
        "share_grant" in members,
        "share_revision" in members,
        "share_origin_at" in {c["name"] for c in inspector.get_columns("learning_records")},
        inspector.has_table("vip_adjustment_receipts"),
    ]
    if db.dialect.name == "sqlite":
        for table in ("ai_messages", "user_error_types"):
            ddl = db.scalar(
                sa.text("SELECT sql FROM sqlite_master WHERE type='table' AND name=:table"),
                {"table": table},
            )
            markers.append("AUTOINCREMENT" in (ddl or "").upper())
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
