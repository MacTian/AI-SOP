"""GitHub Actions release and CI runtime contracts."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_workflows_use_node24_action_releases():
    for name in ("ci.yml", "release.yml"):
        text = (
            ROOT / ".github" / "workflows" / name
        ).read_text(encoding="utf-8")

        assert "actions/checkout@v7.0.1" in text
        assert "actions/setup-python@v7.1.0" in text
        if "actions/setup-node@" in text:
            assert "actions/setup-node@v7.2.0" in text
        for old_action in (
            "actions/checkout@v4",
            "actions/setup-python@v5",
            "actions/setup-node@v4",
        ):
            assert old_action not in text
