"""create login tables

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24 00:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "app_user",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="app_user_email_key"),
    )
    op.create_table(
        "session",
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["app_user.id"], name="session_user_id_fkey"
        ),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.add_column("salary_record", sa.Column("created_by", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "salary_record_created_by_fkey",
        "salary_record",
        "app_user",
        ["created_by"],
        ["id"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("salary_record", "created_by")  # also drops its foreign key
    op.drop_table("session")
    op.drop_table("app_user")
