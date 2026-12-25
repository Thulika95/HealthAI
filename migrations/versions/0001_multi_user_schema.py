"""Multi-user tables: users, health_records, chat_messages, import_log.

The definitions are written out here (not imported from database/models.py) so that
this migration keeps meaning the same thing when the models change later.
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _owner() -> sa.Column:
    return sa.Column(
        "user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(32), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("created_at", sa.String(19), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "health_records",
        sa.Column("id", sa.Integer, primary_key=True),
        _owner(),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("record_date", sa.String(10), nullable=False),
        sa.Column("notes", sa.Text),
        sa.Column("measurement_name", sa.Text),
        sa.Column("measurement_value", sa.Double),
        sa.Column("measurement_unit", sa.Text),
        sa.Column("created_at", sa.String(19), nullable=False),
        sa.Column("updated_at", sa.String(19), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_records_user_date", "health_records", ["user_id", "record_date"])
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Integer, primary_key=True),
        _owner(),
        sa.Column("role", sa.String(9), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("source_kind", sa.String(8)),
        sa.Column("source_label", sa.String(200)),
        sa.Column("created_at", sa.String(19), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_chat_role"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_chat_user", "chat_messages", ["user_id", "id"])
    op.create_table(
        "import_log",
        _owner(),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("imported_at", sa.String(19), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "source_sha256"),
    )


def downgrade():
    for table in ("import_log", "chat_messages", "health_records", "users"):
        op.drop_table(table)
