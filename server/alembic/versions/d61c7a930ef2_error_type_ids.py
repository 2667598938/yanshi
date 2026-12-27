"""Do not reuse a deleted custom error type ID on SQLite."""

from alembic import op

revision = "d61c7a930ef2"
down_revision = "c5f0312de7b9"
branch_labels = None
depends_on = None


def rebuild(autoincrement):
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table(
            "user_error_types",
            recreate="always",
            table_kwargs={"sqlite_autoincrement": autoincrement},
        ):
            pass


def upgrade():
    rebuild(True)


def downgrade():
    rebuild(False)
