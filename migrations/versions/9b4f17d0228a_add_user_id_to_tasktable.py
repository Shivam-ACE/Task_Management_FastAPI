"""Create the original user and task tables, or adopt an existing schema."""

from migrations.legacy_schema import ensure_legacy_tables


revision = "9b4f17d0228a"
down_revision = None


def upgrade() -> None:
    ensure_legacy_tables()


def downgrade() -> None:
    raise RuntimeError("The original tables may predate Alembic and cannot be safely dropped by this revision.")
