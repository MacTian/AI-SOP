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
        "UriBuilder",
        "Uri.UriSchemeHttps",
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


def test_adoption_metrics_doc_contains_baseline_and_commands():
    text = (ROOT / "docs" / "operations" / "adoption-metrics.md").read_text(
        encoding="utf-8"
    )

    for value in (
        "2026-12-16",
        "31",
        "15",
        "48.4%",
        "436",
        "408",
        "traffic/views",
        "traffic/clones",
        "deployment-feedback",
        "v0.3.0",
        "2026-12-29",
        "44.7%",
        "559",
        "506",
    ):
        assert value in text


def test_readmes_link_adoption_metrics():
    for name in ("README.md", "README_zh.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "docs/operations/adoption-metrics.md" in text


def test_configuration_docs_list_loop_demo_and_all_backends():
    for name in ("README.md", "README_zh.md", "CLAUDE.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "SOP_INFERENCE_BACKEND" in text
        assert "`mock`" in text
        assert "`rknn`" in text
        assert "`tensorrt`" in text
        assert "`SOP_CAMERA_LOOP_FILE`" in text
        assert "`SOP_DEMO_REPEAT_SOP`" in text
        assert "`SOP_DEMO_REPEAT_DELAY_SECONDS`" in text
