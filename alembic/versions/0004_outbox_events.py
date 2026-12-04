"""Add durable integration outbox.

Revision ID: 0004_outbox_events
Revises: 0003_media_tickets
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004_outbox_events"
down_revision: Union[str, None] = "0003_media_tickets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.String(),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("next_attempt_epoch", sa.Float(), nullable=False),
        sa.Column("last_error", sa.String(), nullable=True),
        sa.Column("created_at_epoch", sa.Float(), nullable=False),
        sa.Column("delivered_at_epoch", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "event_id",
            "event_type",
            name="uq_outbox_event_type",
        ),
    )
    for column in (
        "event_id",
        "event_type",
        "status",
        "next_attempt_epoch",
        "created_at_epoch",
    ):
        op.create_index(
            f"ix_outbox_events_{column}",
            "outbox_events",
            [column],
        )


def downgrade() -> None:
    op.drop_table("outbox_events")
