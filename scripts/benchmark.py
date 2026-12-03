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
from backend.inference.factory import create_detector  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Benchmark an AI-SOP detector on a video file."
    )
    parser.add_argument("video", help="Video file path")
    parser.add_argument(
        "--model",
        default=None,
        help="Model path (default: the configured backend path)",
    )
    parser.add_argument(
        "--backend",
        choices=["torch", "onnx", "rknn", "tensorrt"],
        default=settings.inference_backend,
        help="Detector runtime to benchmark",
    )
    parser.add_argument(
        "--provider",
        default=settings.inference_provider,
        help="ONNX Runtime provider, e.g. CPUExecutionProvider",
    )
    parser.add_argument(
        "--device",
        default=settings.inference_device,
        help="Torch device, e.g. cpu or cuda:0",
    )
    parser.add_argument("--sample-fps", type=float, default=2.0)
    parser.add_argument("--max-frames", type=int, default=500)
    parser.add_argument("--output", help="Optional JSON output path")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = settings.model_copy(update={
        "inference_backend": args.backend,
        "inference_provider": args.provider,
        "inference_device": args.device,
    })
    detector = create_detector(config)
    default_model_paths = {
        "torch": config.model_path,
        "onnx": config.onnx_model_path,
        "rknn": config.rknn_model_path,
        "tensorrt": config.tensorrt_engine_path,
    }
    model_path = args.model or default_model_paths[args.backend]
    detector.load_model(model_path)

    runtime = {
        "backend": args.backend,
        "model": str(model_path),
    }
    if args.backend == "onnx":
        runtime["provider"] = args.provider
    if args.device:
        runtime["device"] = args.device

    result = benchmark_video(
        args.video,
        detector,
        sample_fps=args.sample_fps,
        max_frames=args.max_frames,
        preprocessor=ImagePreprocessor(),
        runtime=runtime,
    )
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(output, encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
