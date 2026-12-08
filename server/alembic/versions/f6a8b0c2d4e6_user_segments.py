"""user segments and notice segment audience

Revision ID: f6a8b0c2d4e6
Revises: e5f7a9c1b3d4
Create Date: 2026-12-09 02:10:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f6a8b0c2d4e6"
down_revision: Union[str, None] = "e5f7a9c1b3d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_segments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=48), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("description", sa.String(length=300), server_default="", nullable=False),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Integer(), server_default="1", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("version >= 1", name="ck_user_segment_version"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_user_segment_code"),
    )
    with op.batch_alter_table("user_segments", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_user_segments_code"), ["code"], unique=False)

    with op.batch_alter_table("notices", schema=None) as batch_op:
        batch_op.drop_constraint("ck_notice_audience", type_="check")
        batch_op.create_check_constraint(
            "ck_notice_audience",
            "audience IN ('all','user','vip','new_user','segment')",
        )


def downgrade() -> None:
    with op.batch_alter_table("notices", schema=None) as batch_op:
        batch_op.drop_constraint("ck_notice_audience", type_="check")
        batch_op.create_check_constraint(
            "ck_notice_audience",
            "audience IN ('all','user','vip','new_user')",
        )
    with op.batch_alter_table("user_segments", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_user_segments_code"))
    op.drop_table("user_segments")
