"""Add personal projects and optional task assignments."""

import sqlalchemy as sa
from alembic import op


revision = "b13ac9e64f27"
down_revision = "f4a02c17bc48"


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user_table.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.UniqueConstraint("user_id", "name", name="uq_projects_owner_name"),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("user_tasks") as batch:
        batch.add_column(sa.Column("project_id", sa.Integer()))
        batch.create_foreign_key("fk_user_tasks_project_id", "projects", ["project_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_user_tasks_project_id", "user_tasks", ["project_id"])


def downgrade() -> None:
    db = op.get_bind()
    if db.execute(sa.text("SELECT 1 FROM projects LIMIT 1")).first():
        raise RuntimeError("Downgrading would remove existing projects.")
    op.drop_index("ix_user_tasks_project_id", table_name="user_tasks")
    with op.batch_alter_table("user_tasks") as batch:
        batch.drop_constraint("fk_user_tasks_project_id", type_="foreignkey")
        batch.drop_column("project_id")
    op.drop_table("projects")
