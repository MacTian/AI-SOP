"""Data retention cleanup and disk usage reporting."""

from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from backend.config import settings
from backend.models.record import OperationRecord

logger = logging.getLogger(__name__)


def _screenshots_dir() -> Path:
    # Imported lazily so maintenance can run without wiring API modules.
    from backend.api.video import SCREENSHOTS_DIR

    return SCREENSHOTS_DIR


def disk_usage_report(paths: list[Path] | None = None) -> dict:
    """Return free/total bytes and low-space warnings for runtime directories."""
    candidates = paths or [
        _repository_root(),
        _screenshots_dir(),
    ]
    report = []
    warnings = []
    threshold = float(settings.disk_min_free_percent)
    seen: set[Path] = set()
    for candidate in candidates:
        try:
            resolved = Path(candidate).resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            target = resolved if resolved.exists() else resolved.parent
            if not target.exists():
                continue
            usage = shutil.disk_usage(target)
            percent_free = (
                round(usage.free / usage.total * 100, 2)
                if usage.total
                else 0.0
            )
            entry = {
                "path": str(resolved),
                "total_bytes": usage.total,
                "used_bytes": usage.used,
                "free_bytes": usage.free,
                "percent_free": percent_free,
            }
            report.append(entry)
            if percent_free < threshold:
                warnings.append(
                    f"Low disk space at {resolved}: "
                    f"{percent_free}% free (< {threshold}%)"
                )
        except OSError as exc:
            logger.debug("Disk usage check failed for %s: %s", candidate, exc)
    return {
        "paths": report,
        "warnings": warnings,
        "min_free_percent": threshold,
    }


def _repository_root() -> Path:
    return Path(__file__).resolve().parent.parent


def run_retention(
    db_factory,
    *,
    now: datetime | None = None,
    record_retention_days: int | None = None,
    screenshot_retention_days: int | None = None,
    max_delete: int | None = None,
) -> dict:
    """Delete expired operation records and orphaned old screenshots."""
    if not settings.retention_enabled:
        return {
            "enabled": False,
            "deleted_records": 0,
            "deleted_screenshots": 0,
        }

    now = now or datetime.now(timezone.utc)
    record_days = max(
        0,
        int(
            record_retention_days
            if record_retention_days is not None
            else settings.record_retention_days
        ),
    )
    screenshot_days = max(
        0,
        int(
            screenshot_retention_days
            if screenshot_retention_days is not None
            else settings.screenshot_retention_days
        ),
    )
    limit = max(
        1,
        int(
            max_delete
            if max_delete is not None
            else settings.retention_max_delete_per_run
        ),
    )
    record_cutoff = now - timedelta(days=record_days)
    screenshot_cutoff = now - timedelta(days=screenshot_days)

    db: Session = db_factory()
    deleted_records = 0
    try:
        expired = (
            db.query(OperationRecord)
            .filter(OperationRecord.timestamp < record_cutoff)
            .order_by(OperationRecord.id.asc())
            .limit(limit)
            .all()
        )
        expired_paths = {
            str(record.screenshot_path)
            for record in expired
            if record.screenshot_path
        }
        if expired:
            ids = [record.id for record in expired]
            deleted_records = (
                db.query(OperationRecord)
                .filter(OperationRecord.id.in_(ids))
                .delete(synchronize_session=False)
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    deleted_screenshots = _cleanup_screenshots(
        db_factory,
        cutoff=screenshot_cutoff,
        limit=limit,
        hint_paths=expired_paths,
    )
    result = {
        "enabled": True,
        "deleted_records": deleted_records,
        "deleted_screenshots": deleted_screenshots,
        "record_retention_days": record_days,
        "screenshot_retention_days": screenshot_days,
        "ran_at": now.isoformat(),
    }
    if deleted_records or deleted_screenshots:
        logger.info(
            "Retention cleanup removed %s records and %s screenshots",
            deleted_records,
            deleted_screenshots,
        )
    return result


def _cleanup_screenshots(
    db_factory,
    *,
    cutoff: datetime,
    limit: int,
    hint_paths: set[str] | None = None,
) -> int:
    directory = _screenshots_dir()
    if not directory.is_dir():
        return 0

    referenced: set[Path] = set()
    db: Session = db_factory()
    try:
        rows = (
            db.query(OperationRecord.screenshot_path)
            .filter(OperationRecord.screenshot_path.isnot(None))
            .all()
        )
        for (value,) in rows:
            if not value:
                continue
            try:
                referenced.add(Path(value).resolve())
            except OSError:
                continue
    finally:
        db.close()

    base = directory.resolve()
    deleted = 0
    for candidate in sorted(directory.iterdir()):
        if deleted >= limit:
            break
        if not candidate.is_file():
            continue
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if not resolved.is_relative_to(base):
            continue
        # Either the file itself is old, or an expired record referenced it.
        is_old = (
            datetime.fromtimestamp(candidate.stat().st_mtime, tz=timezone.utc)
            < cutoff
        )
        is_hinted = bool(hint_paths and str(resolved) in hint_paths)
        if not (is_old or is_hinted):
            continue
        if resolved in referenced:
            continue
        try:
            candidate.unlink()
            deleted += 1
        except OSError as exc:
            logger.warning("Failed to delete screenshot %s: %s", candidate, exc)
    return deleted
