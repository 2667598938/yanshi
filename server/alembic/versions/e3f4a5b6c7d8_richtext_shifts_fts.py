"""富文本格式、客服打卡与帮助/反馈全文索引。"""

from alembic import op
import sqlalchemy as sa

revision = "e3f4a5b6c7d8"
down_revision = "d2e3f4a5b6c7"
branch_labels = None
depends_on = None


def _fts_sql():
    return [
        """CREATE VIRTUAL TABLE help_articles_fts USING fts5(
            article_id UNINDEXED, title, summary, content, tags,
            tokenize='trigram'
        )""",
        """CREATE VIRTUAL TABLE help_feedback_fts USING fts5(
            feedback_id UNINDEXED, comment,
            tokenize='trigram'
        )""",
        """INSERT INTO help_articles_fts(rowid, article_id, title, summary, content, tags)
           SELECT id, id, title, summary, content, tags FROM help_articles""",
        """INSERT INTO help_feedback_fts(rowid, feedback_id, comment)
           SELECT id, id, comment FROM help_feedback""",
        """CREATE TRIGGER help_articles_fts_ai AFTER INSERT ON help_articles BEGIN
            INSERT INTO help_articles_fts(rowid, article_id, title, summary, content, tags)
            VALUES (new.id, new.id, new.title, new.summary, new.content, new.tags);
        END""",
        """CREATE TRIGGER help_articles_fts_au AFTER UPDATE ON help_articles BEGIN
            DELETE FROM help_articles_fts WHERE rowid = old.id;
            INSERT INTO help_articles_fts(rowid, article_id, title, summary, content, tags)
            VALUES (new.id, new.id, new.title, new.summary, new.content, new.tags);
        END""",
        """CREATE TRIGGER help_articles_fts_ad AFTER DELETE ON help_articles BEGIN
            DELETE FROM help_articles_fts WHERE rowid = old.id;
        END""",
        """CREATE TRIGGER help_feedback_fts_ai AFTER INSERT ON help_feedback BEGIN
            INSERT INTO help_feedback_fts(rowid, feedback_id, comment)
            VALUES (new.id, new.id, new.comment);
        END""",
        """CREATE TRIGGER help_feedback_fts_au AFTER UPDATE ON help_feedback BEGIN
            DELETE FROM help_feedback_fts WHERE rowid = old.id;
            INSERT INTO help_feedback_fts(rowid, feedback_id, comment)
            VALUES (new.id, new.id, new.comment);
        END""",
        """CREATE TRIGGER help_feedback_fts_ad AFTER DELETE ON help_feedback BEGIN
            DELETE FROM help_feedback_fts WHERE rowid = old.id;
        END""",
    ]


def upgrade():
    op.add_column(
        "notices",
        sa.Column("content_format", sa.String(length=12), nullable=False, server_default="plain"),
    )
    op.create_table(
        "support_shifts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("admin_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("note", sa.String(length=200), nullable=False, server_default=""),
    )
    op.create_index("ix_support_shifts_admin_id", "support_shifts", ["admin_id"])
    op.create_index(
        "ix_support_shifts_admin_started", "support_shifts", ["admin_id", "started_at"]
    )
    if op.get_bind().dialect.name == "sqlite":
        for statement in _fts_sql():
            op.execute(statement)


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        for name in (
            "help_articles_fts_ai",
            "help_articles_fts_au",
            "help_articles_fts_ad",
            "help_feedback_fts_ai",
            "help_feedback_fts_au",
            "help_feedback_fts_ad",
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {name}")
        op.execute("DROP TABLE IF EXISTS help_articles_fts")
        op.execute("DROP TABLE IF EXISTS help_feedback_fts")
    op.drop_index("ix_support_shifts_admin_started", table_name="support_shifts")
    op.drop_index("ix_support_shifts_admin_id", table_name="support_shifts")
    op.drop_table("support_shifts")
    with op.batch_alter_table("notices") as batch:
        batch.drop_column("content_format")
