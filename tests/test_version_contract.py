"""Version, changelog, and health contract tests."""

import json
from pathlib import Path

from backend.version import __version__


ROOT = Path(__file__).resolve().parent.parent


def test_version_is_consistent_across_runtime_and_frontend():
    package = json.loads(
        (ROOT / "frontend" / "package.json").read_text(encoding="utf-8")
    )
    package_lock = json.loads(
        (ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8")
    )
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    assert __version__ == "0.3.1"
    assert package["version"] == __version__
    assert package_lock["version"] == __version__
    assert package_lock["packages"][""]["version"] == __version__
    assert f"## {__version__}" in changelog


def test_health_reports_runtime_version(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["version"] == __version__


def test_release_workflow_archives_vite_static_output():
    workflow = (
        ROOT / ".github" / "workflows" / "release.yml"
    ).read_text(encoding="utf-8")

    assert "-C static ." in workflow
    assert "frontend-static.tar.gz" in workflow
    assert "frontend/dist" not in workflow
