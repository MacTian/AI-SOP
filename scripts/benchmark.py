#!/usr/bin/env python3
"""Run a reproducible detector benchmark against a video file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.camera.preprocessor import ImagePreprocessor  # noqa: E402
from backend.config import settings  # noqa: E402
from backend.evaluation.benchmark import benchmark_video  # noqa: E402
from backend.inference.detector import Detector  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Benchmark an AI-SOP detector on a video file."
    )
    parser.add_argument("video", help="Video file path")
    parser.add_argument(
        "--model",
        default=settings.model_path,
        help="YOLO model path",
    )
    parser.add_argument("--sample-fps", type=float, default=2.0)
    parser.add_argument("--max-frames", type=int, default=500)
    parser.add_argument("--output", help="Optional JSON output path")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    detector = Detector()
    detector.load_model(args.model)
    result = benchmark_video(
        args.video,
        detector,
        sample_fps=args.sample_fps,
        max_frames=args.max_frames,
        preprocessor=ImagePreprocessor(),
    )
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(output, encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
