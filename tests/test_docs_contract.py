"""Fork, integration, and license documentation contract tests."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_required_operational_docs_exist():
    for name in (
        "docs/fork-adaptation.md",
        "docs/integrations/dotnet-http-websocket.md",
        "docs/third-party-notices.md",
    ):
        assert (ROOT / name).is_file(), name


def test_readmes_link_operational_docs():
    for name in ("README.md", "README_zh.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "docs/fork-adaptation.md" in text
        assert "docs/integrations/dotnet-http-websocket.md" in text
        assert "docs/third-party-notices.md" in text


def test_dotnet_guide_matches_backend_contracts():
    text = (
        ROOT / "docs" / "integrations" / "dotnet-http-websocket.md"
    ).read_text(encoding="utf-8")

    required = (
        "/api/auth/login",
        "/api/auth/media-ticket",
        "/api/integrations/acks",
        "/ws?ticket=",
        "X-AI-SOP-Ack-Token",
        "ClientWebSocket",
    )
    for value in required:
        assert value in text


def test_license_notice_covers_models_and_demo_assets():
    text = (ROOT / "docs" / "third-party-notices.md").read_text(
        encoding="utf-8"
    )

    for value in (
        "MIT",
        "Ultralytics",
        "hand_landmarker.task",
        "lstm_step_classifier.pt",
        "demo.mp4",
    ):
        assert value in text
