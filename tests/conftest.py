"""Shared test fixtures."""

import atexit
import os
import tempfile

# Isolate the suite from the development database. This must run before any
# backend module imports backend.config / backend.models.database.
_TEST_DB = tempfile.NamedTemporaryFile(
    prefix="ai-sop-test-", suffix=".db", delete=False
)
_TEST_DB.close()
# Keep PostgreSQL CI runs (explicit opt-in URL) but never reuse a developer
# SQLite database for tests.
if not os.environ.get("SOP_DATABASE_URL", "").startswith("postgresql"):
    os.environ["SOP_DATABASE_URL"] = f"sqlite:///{_TEST_DB.name}"


def _remove_test_db():
    try:
        os.unlink(_TEST_DB.name)
    except OSError:
        pass


atexit.register(_remove_test_db)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def client():
    """Create a test client for the FastAPI app (with lifespan)."""
    from backend.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_headers(client):
    """Get auth headers with a valid JWT token for the default admin."""
    resp = client.post("/api/auth/login", data={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sample_sop_data():
    """Sample SOP creation payload."""
    return {
        "sop_id": "test_sop",
        "name": "Test SOP",
        "version": "1.0",
        "description": "A test SOP",
        "max_total_duration": 600,
        "steps": [
            {
                "step_id": "step_1",
                "name": "Pick up item",
                "order": 0,
                "timeout": 60,
                "rule": {
                    "expected_objects": ["person", "hand"],
                    "min_confidence": 0.5,
                    "required_count": 1,
                },
            },
            {
                "step_id": "step_2",
                "name": "Place item",
                "order": 1,
                "timeout": 60,
                "rule": {
                    "expected_objects": ["box"],
                    "min_confidence": 0.5,
                    "required_count": 1,
                },
            },
        ],
    }
