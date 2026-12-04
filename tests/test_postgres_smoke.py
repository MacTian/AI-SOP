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
    from tests.helpers import login_admin

    with TestClient(app) as client:
        token = login_admin(client)

        assert client.get("/health").status_code == 200

        headers = {
            "Authorization": f"Bearer {token}"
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


def test_postgres_concurrent_ack_is_idempotent():
    from concurrent.futures import ThreadPoolExecutor
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from backend.main import app
    from backend.models.database import SessionLocal
    from backend.models.integration_ack import IntegrationAck
    from tests.helpers import login_admin

    event_id = uuid4().hex
    with TestClient(app) as client:
        token = login_admin(client)
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "event_id": event_id,
            "sink": "opcua",
            "status": "acked",
            "detail": {},
        }

        def post_ack():
            return client.post(
                "/api/integrations/acks",
                headers=headers,
                json=payload,
            ).status_code

        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(lambda _index: post_ack(), range(8)))

    assert statuses == [200] * 8
    db = SessionLocal()
    try:
        assert db.query(IntegrationAck).filter_by(
            event_id=event_id
        ).count() == 1
    finally:
        db.close()
