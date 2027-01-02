"""Regression tests for operational hardening: headers, rate limits, retention."""

from datetime import datetime, timedelta, timezone

from backend.api import labeling as labeling_api
from backend.api import video_analysis as video_analysis_api
from backend.config import settings
from backend.login_limiter import login_limiter
from backend.maintenance import run_retention
from backend.models.database import SessionLocal
from backend.models.record import OperationRecord


def test_security_headers_are_present(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["referrer-policy"] == "no-referrer"


def test_login_rate_limit_returns_429_then_recovers(client, monkeypatch):
    monkeypatch.setattr(settings, "login_rate_limit_attempts", 2)
    monkeypatch.setattr(settings, "login_rate_limit_window_seconds", 300)
    monkeypatch.setattr(settings, "login_lockout_seconds", 60)
    login_limiter.clear()
    try:
        for _ in range(2):
            response = client.post(
                "/api/auth/login",
                data={"username": "rl-probe", "password": "wrong-password"},
            )
            assert response.status_code == 401

        blocked = client.post(
            "/api/auth/login",
            data={"username": "rl-probe", "password": "wrong-password"},
        )
        assert blocked.status_code == 429
        assert int(blocked.headers["retry-after"]) >= 1

        # Other usernames from the same client remain unaffected.
        other = client.post(
            "/api/auth/login",
            data={"username": "another-probe", "password": "wrong-password"},
        )
        assert other.status_code == 401
    finally:
        login_limiter.clear()


def test_retention_removes_old_records_and_orphaned_screenshots(
    tmp_path,
    monkeypatch,
):
    from backend.api import video as video_api

    monkeypatch.setattr(video_api, "SCREENSHOTS_DIR", tmp_path)
    now = datetime.now(timezone.utc)
    old_ts = now - timedelta(days=120)
    recent_ts = now - timedelta(days=1)

    old_shot = tmp_path / "old_shot.jpg"
    old_shot.write_bytes(b"old")
    orphan_shot = tmp_path / "orphan_shot.jpg"
    orphan_shot.write_bytes(b"orphan")
    recent_shot = tmp_path / "recent_shot.jpg"
    recent_shot.write_bytes(b"recent")
    for path in (old_shot, orphan_shot, recent_shot):
        old_epoch = (now - timedelta(days=60)).timestamp()
        import os
        os.utime(path, (old_epoch, old_epoch))
    # Newer orphan must be kept.
    fresh_orphan = tmp_path / "fresh_orphan.jpg"
    fresh_orphan.write_bytes(b"fresh")
    import os
    os.utime(fresh_orphan, (now.timestamp(), now.timestamp()))

    db = SessionLocal()
    try:
        db.add(OperationRecord(
            camera_id="default",
            sop_id="retention_test",
            step_id="old",
            step_name="Old",
            status="completed",
            confidence=0.9,
            screenshot_path=str(old_shot),
            timestamp=old_ts,
        ))
        db.add(OperationRecord(
            camera_id="default",
            sop_id="retention_test",
            step_id="recent",
            step_name="Recent",
            status="completed",
            confidence=0.9,
            screenshot_path=str(recent_shot),
            timestamp=recent_ts,
        ))
        db.commit()
    finally:
        db.close()

    result = run_retention(
        SessionLocal,
        now=now,
        record_retention_days=90,
        screenshot_retention_days=30,
        max_delete=100,
    )

    assert result["deleted_records"] >= 1
    assert result["deleted_screenshots"] >= 2
    assert not old_shot.exists()
    assert not orphan_shot.exists()
    assert recent_shot.exists()
    assert fresh_orphan.exists()

    db = SessionLocal()
    try:
        remaining = (
            db.query(OperationRecord)
            .filter(OperationRecord.sop_id == "retention_test")
            .all()
        )
        assert [record.step_id for record in remaining] == ["recent"]
        db.query(OperationRecord).filter(
            OperationRecord.sop_id == "retention_test"
        ).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def test_maintenance_status_requires_admin_and_reports_storage(
    client,
    auth_headers,
):
    assert client.get("/api/maintenance/status").status_code == 401
    response = client.get(
        "/api/maintenance/status",
        headers=auth_headers,
    )
    assert response.status_code == 200
    payload = response.json()
    assert "retention" in payload
    assert "storage" in payload
    assert payload["storage"]["paths"]


def test_video_analysis_rejects_oversized_upload(
    client,
    auth_headers,
    monkeypatch,
):
    monkeypatch.setattr(settings, "video_analysis_max_bytes", 8)
    response = client.post(
        "/api/video/analyze",
        headers=auth_headers,
        files={"file": ("demo.mp4", b"x" * 64, "video/mp4")},
    )
    assert response.status_code == 413


def test_labeling_rejects_oversized_image(
    client,
    auth_headers,
    monkeypatch,
):
    monkeypatch.setattr(settings, "labeling_max_image_bytes", 4)
    response = client.post(
        "/api/label/auto",
        headers=auth_headers,
        files={"file": ("a.jpg", b"123456", "image/jpeg")},
    )
    assert response.status_code == 413


def test_production_requires_stable_secret_key(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    env = {
        "PATH": "/usr/bin:/bin",
        "PYTHONPATH": str(root),
        "SOP_ENVIRONMENT": "production",
        "SOP_SECRET_KEY": "",
        "SOP_INITIAL_ADMIN_PASSWORD": "Prod-Admin-Password-42",
    }
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import backend.config",
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "SOP_SECRET_KEY" in result.stderr
