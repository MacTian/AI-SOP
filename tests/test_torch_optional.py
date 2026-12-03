"""Verify PyTorch stays optional for ONNX-only deployments."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run_import_check(module: str) -> subprocess.CompletedProcess:
    code = (
        "import sys; "
        f"import {module}; "
        "print('torch' in sys.modules)"
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_app_import_does_not_load_torch():
    result = _run_import_check("backend.main")

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"


def test_temporal_runtime_import_does_not_load_torch():
    result = _run_import_check("backend.inference.temporal_runtime")

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"
