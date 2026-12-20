"""Make integration ACK uniqueness per event and sink.

Revision ID: 0010_ack_per_sink
Revises: 0009_runtime_integrity
"""

from typing import Sequence, Union

from alembic import op


revision: str = "0010_ack_per_sink"
down_revision: Union[str, None] = "0009_runtime_integrity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("integration_acks") as batch:
        batch.drop_index("ix_integration_acks_event_id")
        batch.create_index(
            "ix_integration_acks_event_id",
            ["event_id"],
            unique=False,
        )
        batch.create_unique_constraint(
            "uq_integration_ack_event_sink",
            ["event_id", "sink"],
        )


def downgrade() -> None:
    with op.batch_alter_table("integration_acks") as batch:
        batch.drop_constraint(
            "uq_integration_ack_event_sink",
            type_="unique",
        )
        batch.drop_index("ix_integration_acks_event_id")
        batch.create_index(
            "ix_integration_acks_event_id",
            ["event_id"],
            unique=True,
        )
