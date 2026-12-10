"""Add expiring password reset links and credential versions."""

import sqlalchemy as sa
from alembic import op


revision = "f4a02c17bc48"
down_revision = "a5c3b40921db"


def upgrade() -> None:
    with op.batch_alter_table("user_table") as batch:
        batch.add_column(sa.Column("auth_version", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("password_reset_digest", sa.String(64)))
        batch.add_column(sa.Column("password_reset_expires_at", sa.BigInteger()))
        batch.create_unique_constraint("uq_user_table_password_reset_digest", ["password_reset_digest"])
    op.add_column("user_sessions", sa.Column("auth_version", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    db = op.get_bind()
    if db.execute(sa.text("SELECT 1 FROM user_table WHERE auth_version > 0 LIMIT 1")).first():
        raise RuntimeError("Passwords have been reset. Downgrading could restore access for revoked credentials.")
    op.drop_column("user_sessions", "auth_version")
    with op.batch_alter_table("user_table") as batch:
        batch.drop_constraint("uq_user_table_password_reset_digest", type_="unique")
        batch.drop_column("password_reset_expires_at")
        batch.drop_column("password_reset_digest")
        batch.drop_column("auth_version")
