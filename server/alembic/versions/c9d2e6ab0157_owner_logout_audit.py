"""Append-only local owner logout evidence; never create principals or sessions."""

import sqlalchemy as sa

from alembic import op

revision = "c9d2e6ab0157"
down_revision = "b9c01d8ae364"
branch_labels = None
depends_on = None


def upgrade():
    dialect = op.get_bind().dialect.name
    if dialect not in {"sqlite", "postgresql"}:
        raise RuntimeError("Unsupported owner audit dialect")
    op.create_table(
        "owner_session_audit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "principal_id", sa.String(36), sa.ForeignKey("owner_principals.id"), nullable=False
        ),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("result", sa.String(16), nullable=False),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("action = 'session.logout'", name="ck_owner_session_audit_action"),
        sa.CheckConstraint("result = 'revoked'", name="ck_owner_session_audit_result"),
    )
    if dialect == "sqlite":
        # SQLite INSERT OR REPLACE may elide delete triggers by default.
        op.execute("""CREATE TRIGGER owner_audit_no_replace BEFORE INSERT ON owner_session_audit
            WHEN EXISTS (SELECT 1 FROM owner_session_audit WHERE id = NEW.id)
            BEGIN SELECT RAISE(ABORT, 'owner audit is append-only'); END""")
        for verb in ("UPDATE", "DELETE"):
            op.execute(
                f"CREATE TRIGGER owner_audit_no_{verb.lower()} BEFORE {verb} ON owner_session_audit BEGIN SELECT RAISE(ABORT, 'owner audit is append-only'); END"
            )
    else:
        op.execute(
            """CREATE FUNCTION owner_audit_reject_mutation() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'owner audit is append-only'; END; $$"""
        )
        op.execute(
            """CREATE TRIGGER owner_audit_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON owner_session_audit FOR EACH STATEMENT EXECUTE FUNCTION owner_audit_reject_mutation()"""
        )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM owner_session_audit")):
        raise RuntimeError("Owner audit exists: retain schema and roll back application only")
    op.drop_table("owner_session_audit")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION owner_audit_reject_mutation()")
