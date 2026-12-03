"""Opt-in PostgreSQL smoke test (requires SOP_RUN_POSTGRES_TESTS=1)."""

import os

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("SOP_RUN_POSTGRES_TESTS") != "1",
    reason="PostgreSQL smoke test is opt-in",
)


def test_postgres_app_boots_and_authenticates():
    from fastapi.testclient import TestClient

    from backend.main import app

    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            data={"username": "admin", "password": "admin123"},
        )
        assert login.status_code == 200, login.text

        assert client.get("/health").status_code == 200

        headers = {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }
        users = client.get("/api/auth/users", headers=headers)
        assert users.status_code == 200
        assert any(
            user["username"] == "admin"
            for user in users.json()["users"]
        )

    # The Alembic baseline installs the PostgreSQL append-only trigger.
    from sqlalchemy import text

    from backend.models.database import SessionLocal

    db = SessionLocal()
    try:
        with pytest.raises(Exception):
            db.execute(text("UPDATE audit_events SET actor = 'tampered'"))
            db.commit()
        db.rollback()

        with pytest.raises(Exception):
            db.execute(text("DELETE FROM audit_events"))
            db.commit()
        db.rollback()
    finally:
        db.close()
