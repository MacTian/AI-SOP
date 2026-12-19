"""Issue and atomically consume short-lived media tickets."""

from __future__ import annotations

import hashlib
import secrets
import time

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models.media_ticket import MediaTicket
from backend.models.user import User


def _hash_ticket(ticket: str) -> str:
    return hashlib.sha256(ticket.encode("utf-8")).hexdigest()


def issue_media_ticket(
    db: Session,
    user: User,
    *,
    scope: str,
    resource: str,
) -> tuple[str, float]:
    now = time.time()
    db.execute(
        delete(MediaTicket).where(MediaTicket.expires_at_epoch < now)
    )
    ticket = secrets.token_urlsafe(32)
    expires_at = now + max(float(settings.media_ticket_ttl_seconds), 0.0)
    db.add(
        MediaTicket(
            token_hash=_hash_ticket(ticket),
            user_id=user.id,
            token_version=int(getattr(user, "token_version", 0) or 0),
            scope=scope,
            resource=resource,
            expires_at_epoch=expires_at,
        )
    )
    db.flush()
    return ticket, expires_at


def consume_media_ticket(
    db: Session,
    ticket: str,
    *,
    scope: str,
    resource: str,
) -> User | None:
    now = time.time()
    token_hash = _hash_ticket(ticket)
    result = db.execute(
        update(MediaTicket)
        .where(
            MediaTicket.token_hash == token_hash,
            MediaTicket.scope == scope,
            MediaTicket.resource == resource,
            MediaTicket.used_at_epoch.is_(None),
            MediaTicket.expires_at_epoch > now,
        )
        .values(used_at_epoch=now)
    )
    if result.rowcount != 1:
        db.rollback()
        return None

    media_ticket = db.get(MediaTicket, token_hash)
    user = db.get(User, media_ticket.user_id) if media_ticket else None
    if (
        user is None
        or not getattr(user, "is_active", True)
        or getattr(user, "must_change_password", False)
        or int(getattr(media_ticket, "token_version", 0) or 0)
        != int(getattr(user, "token_version", 0) or 0)
    ):
        db.rollback()
        return None
    db.commit()
    return user
