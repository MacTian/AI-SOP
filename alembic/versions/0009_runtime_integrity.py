"""Persist SOP run outcomes and alert cooldown state.

Revision ID: 0009_runtime_integrity
Revises: 0008_alert_persistence
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0009_runtime_integrity"
down_revision: Union[str, None] = "0008_alert_persistence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sop_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("sop_id", sa.String(), nullable=False),
        sa.Column("camera_id", sa.String(), nullable=False),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("definition_version", sa.String(), nullable=False),
        sa.Column("definition_hash", sa.String(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_steps", sa.Integer(), nullable=False),
        sa.Column("completed_step_count", sa.Integer(), nullable=False),
        sa.Column("skipped_step_count", sa.Integer(), nullable=False),
        sa.Column("failed_step_ids", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    for column, unique in (
        ("run_id", True),
        ("sop_id", False),
        ("camera_id", False),
        ("outcome", False),
    ):
        op.create_index(
            f"ix_sop_runs_{column}",
            "sop_runs",
            [column],
            unique=unique,
        )
    op.create_table(
        "alert_states",
        sa.Column("state_key", sa.String(), nullable=False),
        sa.Column("last_alert_time_epoch", sa.Float(), nullable=False),
        sa.Column("repeat_count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("state_key"),
    )


def downgrade() -> None:
    op.drop_table("alert_states")
    op.drop_table("sop_runs")
