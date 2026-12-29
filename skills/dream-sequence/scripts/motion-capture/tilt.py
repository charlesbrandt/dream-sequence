#!/usr/bin/env python3
"""Estimate the one camera tilt behind several pieces of a fixed-camera video.

    tilt.py <piece-dir> <piece-dir> ...

Each piece-dir is a mocap.py output folder with a finished capture. A single piece
often lacks the movement toward and away from the camera that the fit needs; all
of them together usually have it. Prints a value to pass as --pitch. It assumes a
flat floor. Needs Blender, no GPU.
"""
import argparse, sys, tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mocap  # noqa: E402

ANGLES = np.arange(-30, 30.01, .25)


def costs(group: np.ndarray) -> np.ndarray:
    """How uneven one track's foot height is at each candidate tilt, weighted by length."""
    out = []
    for t in np.radians(ANGLES):
        z = (-np.sin(t) * group[:, :, 1] + np.cos(t) * group[:, :, 2]).min(axis=1)
        out.append(len(group) * (np.percentile(z, 85) - np.percentile(z, 15)))
    return np.array(out)


def depth(group: np.ndarray) -> float:
    y = group[:, :, 1].mean(axis=1)
    return float(np.percentile(y, 95) - np.percentile(y, 5))


def best(table: np.ndarray) -> float:
    return float(ANGLES[table.sum(axis=0).argmin()])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pieces", type=Path, nargs="+")
    a = ap.parse_args()
    tables = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, piece in enumerate(a.pieces):
            feet = Path(tmp) / f"{i}.npz"
            mocap.blender("scene.py", piece.resolve() / "capture", tmp, "--feet-only", feet)
            groups = list(np.load(feet).values())
            useful = [g for g in groups if depth(g) >= 0.25]
            if useful:
                table = np.array([costs(g) for g in useful])
                tables.append(table.sum(axis=0))
                print(f"TILT {piece.name}: alone {best(table):.2f} deg, depth {max(map(depth, useful)):.2f} m")
            else:
                print(f"TILT {piece.name}: too little movement in depth, not used")
    if not tables:
        raise SystemExit("nobody moves toward or away from the camera: the tilt cannot be fitted")
    tables = np.array(tables)
    rng = np.random.default_rng(0)  # same answer every run
    again = [best(tables[rng.integers(0, len(tables), len(tables))]) for _ in range(2000)]
    low, high = np.percentile(again, [5, 95])
    estimate = best(tables)
    print(f"TILT all {len(tables)} usable pieces: {estimate:.2f} deg "
          f"(resampling the pieces: {low:.1f} to {high:.1f})")
    if abs(estimate) >= ANGLES[-1]:
        print("TILT WARNING: at the edge of the search range; do not use it")


if __name__ == "__main__":
    main()
