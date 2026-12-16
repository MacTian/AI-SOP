"""First-run documentation and environment contract tests."""

import os
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent.parent
ENTRY_DOCS = ("README.md", "README_zh.md", "QUICKSTART_EN.md")


def test_all_entry_docs_use_the_same_demo_and_production_commands():
    for name in ENTRY_DOCS:
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "docker compose -f docker-compose.demo.yml up --build" in text
        assert "admin / admin123" in text
        assert "cp .env.example .env" in text
        assert "docker compose up --build" in text
        assert "SOP_INITIAL_ADMIN_PASSWORD" in text
        assert "SOP_SECRET_KEY" in text


def test_production_compose_passes_required_secrets_from_environment():
    compose = yaml.safe_load(
        (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    )
    service = compose["services"]["sop-monitor"]
    environment = service["environment"]

    assert "devices" not in service
    assert environment["SOP_INITIAL_ADMIN_PASSWORD"] == (
        "${SOP_INITIAL_ADMIN_PASSWORD:-}"
    )
    assert environment["SOP_SECRET_KEY"] == "${SOP_SECRET_KEY:-}"
    assert environment["SOP_CAMERA_ENABLED"] == (
        "${SOP_CAMERA_ENABLED:-true}"
    )
    assert "admin123" not in str(environment)


def test_env_example_contains_no_secret_value():
    values = {}
    for raw_line in (ROOT / ".env.example").read_text(
        encoding="utf-8"
    ).splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        values[key] = value

    assert values["SOP_INITIAL_ADMIN_PASSWORD"] == ""
    assert values["SOP_SECRET_KEY"] == ""
    assert "admin123" not in str(values)
    assert values["SOP_CAMERA_DEVICE"] == "0"


def test_node_version_is_consistent():
    nvmrc = (ROOT / ".nvmrc").read_text(encoding="utf-8").strip()
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    container_tests = (
        ROOT / "tests" / "test_container_config.py"
    ).read_text(encoding="utf-8")

    assert nvmrc == "24.22.2"
    assert "FROM node:24.22.2-slim AS frontend-build" in dockerfile
    assert "FROM node:24.22.2-slim AS frontend-build" in container_tests


def test_usb_camera_device_mapping_is_an_optional_override():
    override = yaml.safe_load(
        (ROOT / "docker-compose.usb.yml").read_text(encoding="utf-8")
    )

    assert override["services"]["sop-monitor"]["devices"] == [
        "/dev/video0:/dev/video0"
    ]


def test_readmes_document_secret_and_usb_overrides():
    for name in ("README.md", "README_zh.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "docker-compose.usb.yml" in text
        assert "SOP_BINDINGS_PATH" in text


def test_blank_secret_key_env_is_never_used_as_a_signing_key():
    env = os.environ.copy()
    env["SOP_SECRET_KEY"] = ""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from backend.config import settings; "
                "assert settings.secret_key; "
                "assert settings.secret_key != "
                "'sop-monitor-secret-key-change-in-production'"
            ),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
