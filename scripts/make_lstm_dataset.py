#!/usr/bin/env python3
"""Generate a small labeled LSTM dataset (.npz) for smoke testing.

Usage:
  python scripts/make_lstm_dataset.py --output /tmp/lstm_demo.npz
"""

import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.inference.mock_data import generate_step_sequence  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="lstm_demo.npz")
    parser.add_argument("--classes", type=int, default=3)
    parser.add_argument("--samples-per-class", type=int, default=12)
    parser.add_argument("--timesteps", type=int, default=16)
    args = parser.parse_args()

    if args.classes < 2:
        parser.error("--classes must be >= 2")
    if args.samples_per_class < 2:
        parser.error("--samples-per-class must be >= 2")

    sequences = []
    labels = []
    for class_id in range(args.classes):
        for _ in range(args.samples_per_class):
            sequences.append(
                generate_step_sequence(
                    class_id,
                    args.classes,
                    args.timesteps,
                )
            )
            labels.append(class_id)
    X = np.stack(sequences).astype(np.float32)
    y = np.asarray(labels, dtype=np.int64)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output,
        X=X,
        y=y,
        class_names=np.asarray(
            [f"step_{index}" for index in range(args.classes)],
            dtype=object,
        ),
    )
    print(f"Wrote {output} with X={X.shape}, y={y.shape}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
