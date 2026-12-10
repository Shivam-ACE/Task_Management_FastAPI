"""Add revocable browser sessions and Google account identities."""

from alembic import op
import sqlalchemy as sa

from migrations.legacy_schema import ensure_legacy_tables


revision = "a5c3b40921db"
down_revision = "973c0899a4ea"


def upgrade() -> None:
    # Some databases are stamped at the old destructive revision without any tables.
    ensure_legacy_tables()
    db = op.get_bind()
    with op.batch_alter_table("user_table") as batch:
        batch.alter_column("hashed_password", existing_type=sa.String(), nullable=True)
        batch.add_column(sa.Column("google_sub", sa.String()))
        batch.create_unique_constraint("uq_user_table_google_sub", ["google_sub"])

    if "user_id" not in {column["name"] for column in sa.inspect(db).get_columns("user_tasks")}:
        with op.batch_alter_table("user_tasks") as batch:
            batch.add_column(sa.Column("user_id", sa.Integer()))
            batch.create_foreign_key("fk_user_tasks_user_id", "user_table", ["user_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_user_tasks_user_id", "user_tasks", ["user_id"], if_not_exists=True)

    op.create_table(
        "user_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user_table.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])


def downgrade() -> None:
    db = op.get_bind()
    if db.execute(sa.text("SELECT 1 FROM user_table WHERE hashed_password IS NULL LIMIT 1")).first():
        raise RuntimeError("A Google-only account exists; downgrading would remove its only login method.")
    op.drop_table("user_sessions")
    op.drop_index("ix_user_tasks_user_id", table_name="user_tasks")
    with op.batch_alter_table("user_table") as batch:
        batch.drop_constraint("uq_user_table_google_sub", type_="unique")
        batch.drop_column("google_sub")
        batch.alter_column("hashed_password", existing_type=sa.String(), nullable=False)
