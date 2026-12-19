#!/usr/bin/env python3
"""The walk seen from the side over a plain floor, and how far the paws slide.

  python3 blender/walk_test.py

Writes renders/blockout/blender/side.mp4.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

import gait  # noqa: E402
import shots  # noqa: E402
import walkcat  # noqa: E402
from lib import BUILD, Assets  # noqa: E402
from render import BINARY, scene_text  # noqa: E402

OUT = HERE.parent.parent / "renders/blockout/blender"
W, H = 960, 420


def side(walker):
    def fn(st, t):
        shots.floor(st, -1.0, 1.8, -0.6, 1.0)
        for k in range(-3, 13):  # marks to judge sliding against
            st.box((k * 0.1, 0.16, 0.002), (0.008, 0.10, 0.004), (0.25, 0.20, 0.18))
        walker(st, np.eye(4), t)
        return shots.cam((0.38, -1.75, 0.42), (0.38, 0, 0.17), 44, sun_dir=(-0.2, -0.8, 0.55))
    return fn


def paw_slip(walk):
    """Distance each paw's sole moves along the floor while it is flat on it."""
    pos = walk["pos"]
    rest = pos[0]  # everything is standing on frame 0
    phases = [gait.phase(i / walkcat.FPS) for i in range(len(pos))]
    for key in ("FL", "FR", "BL", "BR"):
        x0 = 0.118 if key[0] == "F" else -0.115
        y0 = 0.052 if key[1] == "L" else -0.052
        sole = (rest[:, 2] < 0.012) & (np.abs(rest[:, 0] - x0) < 0.025) & (np.abs(rest[:, 1] - y0) < 0.025)
        track = pos[:, sole, 0].mean(axis=1)
        # frames where the heel is rolling up are meant to move
        down = [gait.paw(key, p)[2] is None and gait.paw_shape(key, p)[0] < 0.02 for p in phases]
        steps = [abs(float(track[i + 1] - track[i])) for i in range(len(pos) - 1) if down[i] and down[i + 1]]
        print(f"{key}: travelled {track[-1] - track[0]:.2f} m, slid {sum(steps) * 1000:.0f} mm while planted "
              f"(worst frame {max(steps) * 1000:.1f} mm)")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    assets = Assets()
    walker = walkcat.Walker(assets)
    assets.write(BUILD / "walk-test-meshes.bin")
    scene = BUILD / "walk-test.scene"
    scene.write_text(scene_text(assets, side(walker), [i / walkcat.FPS for i in range(len(walker.names))], W, H))
    r = subprocess.Popen([BINARY, BUILD / "walk-test-meshes.bin", scene], stdout=subprocess.PIPE)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                    "-r", str(walkcat.FPS), "-i", "-", "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p",
                    OUT / "side.mp4"], stdin=r.stdout, check=True)
    r.stdout.close()
    if r.wait():
        raise SystemExit("render failed")
    paw_slip(np.load(walkcat.baked("walk") / "frames.npz"))


if __name__ == "__main__":
    main()
