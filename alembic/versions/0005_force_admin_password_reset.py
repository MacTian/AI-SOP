"""Force legacy administrator password reset.

Revision ID: 0005_force_admin_password_reset
Revises: 0004_outbox_events
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005_force_admin_password_reset"
down_revision: Union[str, None] = "0004_outbox_events"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "token_version",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.execute(
        "UPDATE users SET must_change_password = true "
        "WHERE username = 'admin'"
    )


def downgrade() -> None:
    op.drop_column("users", "token_version")
