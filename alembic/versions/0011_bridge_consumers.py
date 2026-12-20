"""Track Bridge consumer heartbeat liveness.

Revision ID: 0011_bridge_consumers
Revises: 0010_ack_per_sink
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0011_bridge_consumers"
down_revision: Union[str, None] = "0010_ack_per_sink"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bridge_consumers",
        sa.Column("consumer_id", sa.String(), nullable=False),
        sa.Column("last_seen_epoch", sa.Float(), nullable=False),
        sa.Column("info", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("consumer_id"),
    )


def downgrade() -> None:
    op.drop_table("bridge_consumers")
