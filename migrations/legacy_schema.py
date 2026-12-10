import sqlalchemy as sa
from alembic import op


def ensure_legacy_tables() -> None:
    """Create missing base tables without replacing tables created by older app versions."""
    op.create_table(
        "user_table",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("username", sa.String(), nullable=False),
        sa.Column("hashed_password", sa.String(), nullable=False),
        sa.Column("email", sa.String()),
        if_not_exists=True,
    )
    op.create_index("ix_user_table_username", "user_table", ["username"], unique=True, if_not_exists=True)
    op.create_index("ix_user_table_email", "user_table", ["email"], unique=True, if_not_exists=True)
    op.create_table(
        "user_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String()),
        sa.Column("description", sa.String()),
        sa.Column("is_completed", sa.Boolean()),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user_table.id", ondelete="CASCADE")),
        if_not_exists=True,
    )
