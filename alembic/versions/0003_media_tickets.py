"""Add single-use media authentication tickets.

Revision ID: 0003_media_tickets
Revises: 0002_forced_password_change
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_media_tickets"
down_revision: Union[str, None] = "0002_forced_password_change"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "media_tickets",
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("scope", sa.String(), nullable=False),
        sa.Column("resource", sa.String(), nullable=False),
        sa.Column("expires_at_epoch", sa.Float(), nullable=False),
        sa.Column("used_at_epoch", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_index(
        "ix_media_tickets_user_id",
        "media_tickets",
        ["user_id"],
    )
    op.create_index(
        "ix_media_tickets_scope",
        "media_tickets",
        ["scope"],
    )
    op.create_index(
        "ix_media_tickets_resource",
        "media_tickets",
        ["resource"],
    )
    op.create_index(
        "ix_media_tickets_expires_at_epoch",
        "media_tickets",
        ["expires_at_epoch"],
    )


def downgrade() -> None:
    op.drop_table("media_tickets")
