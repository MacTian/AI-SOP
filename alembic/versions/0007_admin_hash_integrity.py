"""Lock down administrators whose bcrypt hashes cannot be parsed.

Revision ID: 0007_admin_hash_integrity
Revises: 0006_legacy_admin_lockdown
"""

from typing import Sequence, Union

import bcrypt
from alembic import op
import sqlalchemy as sa


revision: str = "0007_admin_hash_integrity"
down_revision: Union[str, None] = "0006_legacy_admin_lockdown"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_BCRYPT_INTEGRITY_PROBE = b"admin-hash-integrity-probe"


def _is_valid_bcrypt_hash(value) -> bool:
    try:
        if isinstance(value, str):
            encoded = value.encode("utf-8")
        elif isinstance(value, (bytes, bytearray)):
            encoded = bytes(value)
        else:
            return False
        if not encoded:
            return False
        bcrypt.checkpw(_BCRYPT_INTEGRITY_PROBE, encoded)
        return True
    except Exception:
        return False


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "admin_recovery_required",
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
        if _is_valid_bcrypt_hash(row.hashed_password):
            continue
        bind.execute(
            sa.text(
                "UPDATE users SET is_active = false, "
                "must_change_password = true, "
                "token_version = token_version + 1, "
                "admin_recovery_required = true "
                "WHERE id = :user_id"
            ),
            {"user_id": row.id},
        )


def downgrade() -> None:
    op.drop_column("users", "admin_recovery_required")
