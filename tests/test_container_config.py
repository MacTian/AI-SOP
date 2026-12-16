"""Regression checks for production container configuration."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_dockerfile_declares_healthcheck_and_runtime_port():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert "FROM node:24.22.2-slim AS frontend-build" in dockerfile
    assert "PIP_RETRIES=5" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "http://127.0.0.1:8000/health" in dockerfile
    assert "EXPOSE 8000" in dockerfile
    assert '"backend.main:app"' in dockerfile


def test_dockerignore_excludes_generated_python_artifacts():
    dockerignore = {
        line.strip()
        for line in (ROOT / ".dockerignore").read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip() and not line.startswith("#")
    }

    assert "**/__pycache__" in dockerignore
    assert "**/*.pyc" in dockerignore
