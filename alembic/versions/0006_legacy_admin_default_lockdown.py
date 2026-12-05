"""Lock down legacy administrators still using admin123.

Revision ID: 0006_legacy_admin_default_lockdown
Revises: 0005_force_admin_password_reset
"""

from typing import Sequence, Union

import bcrypt
from alembic import op
import sqlalchemy as sa


revision: str = "0006_legacy_admin_default_lockdown"
down_revision: Union[str, None] = "0005_force_admin_password_reset"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "legacy_default_password_detected",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT id, hashed_password FROM users "
            "WHERE username = 'admin'"
        )
    ).fetchall()
    for row in rows:
        try:
            matches = bcrypt.checkpw(
                b"admin123",
                str(row.hashed_password).encode("utf-8"),
            )
        except (TypeError, ValueError):
            matches = False
        if matches:
            bind.execute(
                sa.text(
                    "UPDATE users SET is_active = false, "
                    "must_change_password = true, "
                    "token_version = token_version + 1, "
                    "legacy_default_password_detected = true "
                    "WHERE id = :user_id"
                ),
                {"user_id": row.id},
            )


def downgrade() -> None:
    op.drop_column("users", "legacy_default_password_detected")
