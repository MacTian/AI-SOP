"""Generate a deterministic synthetic SOP demo video."""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    parser.add_argument("--fps", type=int, default=12)
    parser.add_argument("--seconds", type=int, default=15)
    return parser.parse_args()


def generate_video(
    output_path: Path,
    width: int,
    height: int,
    fps: int,
    seconds: int,
) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(output_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        float(fps),
        (width, height),
    )
    if not writer.isOpened():
        raise RuntimeError(f"Cannot open video output: {output_path}")

    frame_count = max(fps * seconds, 1)
    try:
        for index in range(frame_count):
            frame = np.full((height, width, 3), 248, dtype=np.uint8)
            cv2.line(
                frame,
                (width // 8, height * 3 // 4),
                (width * 7 // 8, height * 3 // 4),
                (190, 198, 210),
                max(height // 90, 1),
            )
            progress = index / max(frame_count - 1, 1)
            item_width = max(width // 5, 24)
            item_height = max(height // 3, 24)
            x1 = int(width / 8 + progress * (width * 3 / 5))
            y1 = int(height * 0.28)
            x2 = min(x1 + item_width, width - 1)
            y2 = min(y1 + item_height, height - 1)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (48, 112, 188), -1)
            cv2.putText(
                frame,
                "AI SOP Monitor offline demo",
                (max(width // 30, 10), max(height // 8, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                max(min(width, height) / 520, 0.35),
                (42, 52, 68),
                1,
                cv2.LINE_AA,
            )
            writer.write(frame)
    finally:
        writer.release()
    return frame_count


def main() -> None:
    args = parse_args()
    frames = generate_video(
        Path(args.output),
        max(args.width, 32),
        max(args.height, 24),
        max(args.fps, 1),
        max(args.seconds, 1),
    )
    print(f"generated {frames} frames at {args.output}")


if __name__ == "__main__":
    main()
