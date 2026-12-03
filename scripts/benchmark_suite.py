#!/usr/bin/env python3
"""Run a multi-backend benchmark suite from a JSON manifest."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.camera.preprocessor import ImagePreprocessor  # noqa: E402
from backend.config import settings  # noqa: E402
from backend.evaluation.benchmark import (  # noqa: E402
    benchmark_video,
    build_suite_report,
)
from backend.inference.factory import create_detector  # noqa: E402


def _default_model(config, backend: str) -> str:
    return {
        "torch": config.model_path,
        "onnx": config.onnx_model_path,
        "rknn": config.rknn_model_path,
        "tensorrt": config.tensorrt_engine_path,
    }[backend]


def run_suite(manifest: dict) -> list[dict]:
    """Execute every run in the manifest and return per-run reports."""
    runs = []
    for entry in manifest.get("runs", []):
        backend = entry.get("backend", "torch")
        config = settings.model_copy(update={
            "inference_backend": backend,
            "inference_provider": entry.get(
                "provider", settings.inference_provider
            ),
            "inference_device": entry.get(
                "device", settings.inference_device
            ),
        })
        model_path = entry.get("model") or _default_model(config, backend)

        detector = create_detector(config)
        detector.load_model(model_path)
        report = benchmark_video(
            entry["video"],
            detector,
            sample_fps=float(entry.get("sample_fps", 2.0)),
            max_frames=int(entry.get("max_frames", 500)),
            preprocessor=ImagePreprocessor(),
            runtime={
                "backend": backend,
                "model": str(model_path),
                "provider": entry.get("provider"),
                "device": entry.get("device"),
            },
        )
        report["name"] = entry.get(
            "name", Path(entry["video"]).stem
        )
        runs.append(report)
    return runs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a benchmark suite described by a JSON manifest."
    )
    parser.add_argument("manifest", help="Suite manifest JSON path")
    parser.add_argument("--output", help="Optional JSON report path")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    manifest = json.loads(
        Path(args.manifest).read_text(encoding="utf-8")
    )
    report = build_suite_report(manifest, run_suite(manifest))
    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(output, encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
