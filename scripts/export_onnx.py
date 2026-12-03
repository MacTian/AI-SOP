#!/usr/bin/env python3
"""Export an ultralytics YOLO model to ONNX with a class-name sidecar."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export a YOLO model to ONNX for AI-SOP ONNX deployments."
    )
    parser.add_argument(
        "model",
        help="Path or name of the ultralytics model, e.g. yolo26n.pt",
    )
    parser.add_argument(
        "--output",
        help="Destination .onnx path (default: next to the source model)",
    )
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--opset", type=int, default=12)
    parser.add_argument(
        "--simplify",
        action="store_true",
        help="Run onnx-simplifier after export (requires onnxsim)",
    )
    return parser.parse_args()


def write_class_names(names, model_path: Path) -> Path:
    """Write an ordered class-name sidecar next to the ONNX model."""
    if isinstance(names, dict):
        ordered = sorted(names.items(), key=lambda item: int(item[0]))
        values = [str(name) for _, name in ordered]
    else:
        values = [str(name) for name in names]

    sidecar = Path(f"{model_path}.names.json")
    sidecar.write_text(
        json.dumps(values, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return sidecar


def export(
    model_ref: str,
    output: str | None = None,
    imgsz: int = 640,
    opset: int = 12,
    simplify: bool = False,
) -> tuple[Path, Path]:
    from ultralytics import YOLO

    model = YOLO(model_ref)
    exported = Path(
        model.export(
            format="onnx",
            imgsz=imgsz,
            opset=opset,
            simplify=simplify,
            dynamic=False,
        )
    )

    if output:
        target = Path(output)
        target.parent.mkdir(parents=True, exist_ok=True)
        if exported.resolve() != target.resolve():
            exported.replace(target)
        exported = target

    sidecar = write_class_names(model.names, exported)
    return exported, sidecar


def main() -> int:
    args = parse_args()
    model_path, sidecar = export(
        args.model,
        output=args.output,
        imgsz=args.imgsz,
        opset=args.opset,
        simplify=args.simplify,
    )
    print(json.dumps({
        "onnx": str(model_path),
        "class_names": str(sidecar),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
