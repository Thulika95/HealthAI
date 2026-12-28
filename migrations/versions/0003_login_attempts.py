"""Recent login and invite-code attempts, for rate limiting. Keys are stored hashed."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "login_attempts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("attempted_at", sa.Double, nullable=False),
    )
    op.create_index("ix_attempts_key", "login_attempts", ["key_hash", "attempted_at"])


def downgrade():
    op.drop_table("login_attempts")
