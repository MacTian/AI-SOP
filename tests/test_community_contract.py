"""Contributor and issue template contract tests."""

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent.parent


def test_required_community_files_exist():
    required = (
        ".github/ISSUE_TEMPLATE/config.yml",
        ".github/ISSUE_TEMPLATE/deployment-feedback.yml",
        ".github/ISSUE_TEMPLATE/bug-report.yml",
        ".github/ISSUE_TEMPLATE/feature-request.yml",
        ".github/pull_request_template.md",
        "CONTRIBUTING.md",
        "docs/operations/release-checklist.md",
        "SECURITY.md",
    )
    for name in required:
        assert (ROOT / name).is_file(), name


def test_feature_request_template_collects_scenario_and_willingness():
    form = yaml.safe_load(
        (ROOT / ".github" / "ISSUE_TEMPLATE" / "feature-request.yml")
        .read_text(encoding="utf-8")
    )
    field_ids = {
        field.get("id")
        for field in form["body"]
        if field.get("id")
    }

    assert form["name"] == "功能建议 / 场景适配"
    assert {
        "scenario",
        "problem",
        "proposal",
        "area",
        "contribute",
    } <= field_ids
    serialized = str(form)
    assert "密码" in serialized
    assert "Token" in serialized


def test_deployment_feedback_captures_environment_and_health():
    form = yaml.safe_load(
        (ROOT / ".github" / "ISSUE_TEMPLATE" / "deployment-feedback.yml")
        .read_text(encoding="utf-8")
    )
    field_ids = {
        field.get("id")
        for field in form["body"]
        if field.get("id")
    }

    assert form["name"] == "部署反馈"
    assert {
        "deployment",
        "hardware",
        "inference",
        "steps",
        "health",
        "logs",
    } <= field_ids
    serialized = str(form)
    assert "密码" in serialized
    assert "Token" in serialized


def test_contribution_docs_include_verification_and_private_security_path():
    contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")

    assert "python3 -m pytest -q" in contributing
    assert "npm run build" in contributing
    assert "docs/operations/release-checklist.md" in contributing
    assert "Security Advisories" in security
    assert "公开 Issue" in security


def test_readme_links_feedback_and_contributing():
    offline_demo_anchors = {
        "README.md": "README.md#option-1-3-minute-offline-demo",
        "README_zh.md": "README_zh.md#方式一3-分钟离线演示",
    }
    for name, offline_demo_anchor in offline_demo_anchors.items():
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "CONTRIBUTING.md" in text
        assert "deployment-feedback.yml" in text
        assert "feature-request.yml" in text
        assert "SECURITY.md" in text
        assert offline_demo_anchor in text
