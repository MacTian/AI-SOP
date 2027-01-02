"""Shared test fixtures."""

import atexit
import os
import shutil
import tempfile
from pathlib import Path

# Isolate the suite from the development database. This must run before any
# backend module imports backend.config / backend.models.database.
_TEST_DB = tempfile.NamedTemporaryFile(
    prefix="ai-sop-test-", suffix=".db", delete=False
)
_TEST_DB.close()

# PostgreSQL tests require an explicit opt-in URL; never reuse a developer's
# SOP_DATABASE_URL (it may be a real deployment).
_test_postgres = os.environ.get("SOP_TEST_DATABASE_URL", "")
if _test_postgres.startswith("postgresql"):
    os.environ["SOP_DATABASE_URL"] = _test_postgres
else:
    os.environ["SOP_DATABASE_URL"] = f"sqlite:///{_TEST_DB.name}"
os.environ["SOP_INITIAL_ADMIN_PASSWORD"] = "Test-Admin-Initial-42"
os.environ["SOP_DEMO_MODE"] = "false"
os.environ["SOP_CAMERA_ENABLED"] = "false"

# Keep SOP YAML, bindings, and dead-letter files inside a temp directory so a
# failing test cannot leak artifacts into the repository.
_TEST_STATE = Path(tempfile.mkdtemp(prefix="ai-sop-state-"))
_REPO_SOP_DIR = Path(__file__).resolve().parent.parent / "sop_definitions"
shutil.copytree(_REPO_SOP_DIR, _TEST_STATE / "sop_definitions")

from backend.config import settings  # noqa: E402

settings.sop_dir = str(_TEST_STATE / "sop_definitions")
settings.bindings_path = str(_TEST_STATE / "sop_bindings.yaml")
settings.dead_letter_path = str(_TEST_STATE / "dead_letters.jsonl")
settings.state_path = str(_TEST_STATE / "sop_state.json")
# The real worker ticks immediately on startup; keep its periodic wakeup out
# of test cleanup unless a test drives tick_once explicitly.
settings.outbox_poll_interval_seconds = 300.0


def _cleanup_test_state():
    try:
        os.unlink(_TEST_DB.name)
    except OSError:
        pass
    shutil.rmtree(_TEST_STATE, ignore_errors=True)


atexit.register(_cleanup_test_state)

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
    """Get admin headers after completing the forced bootstrap change."""
    from tests.helpers import login_admin

    token = login_admin(client)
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
