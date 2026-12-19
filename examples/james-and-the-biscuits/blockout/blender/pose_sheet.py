#!/usr/bin/env python3
"""James from five sides, one row per body, for comparing poses of the same cat.

  python3 blender/pose_sheet.py walk,sit,sitpose [OUT.png]

A name starting "sit" or "curl" is staged with its head and tail by lib.py; anything else
is a motion, drawn at its first frame. Writes ../renders/blockout/pose-sheet.png.
"""
import subprocess
import sys
from math import cos, radians, sin
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

import lib  # noqa: E402
import shots  # noqa: E402
import walkcat  # noqa: E402
from render import BINARY, scene_text  # noqa: E402

W, H = 420, 380
VIEWS = (0, 45, 90, 135, 180)  # degrees round from his front


def view(name, actor, deg):
    def fn(st):
        shots.floor(st, -1.0, 1.0, -1.0, 1.0)
        z = 0.2
        if name.startswith("sit"):
            lib.SIT_BODY[:] = actor.names[0]
            lib.cat_sitting(st, np.eye(4))
        elif name.startswith("curl"):
            lib.CURL_BODY[:] = actor.names[0]
            lib.cat_curled(st, np.eye(4))
            z = 0.1
        else:
            actor(st, np.eye(4), 0.0)
        a = radians(deg)
        return shots.cam((1.05 * cos(a), -1.05 * sin(a), z + 0.22), (0, 0, z), 36,
                         sun_dir=(0.5 * cos(a) - 0.3, -0.5 * sin(a) - 0.3, 0.6))
    return fn


def main():
    names = sys.argv[1].split(",")
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE.parent.parent / "renders/blockout/pose-sheet.png"
    assets = lib.Assets()
    actors = {n: walkcat.Walker(assets, n) for n in names}
    fns = [view(n, actors[n], d) for n in names for d in VIEWS]
    meshes, scene = lib.BUILD / "pose-sheet-meshes.bin", lib.BUILD / "pose-sheet.scene"
    assets.write(meshes)
    scene.write_text(scene_text(assets, lambda st, t: fns[int(t)](st), range(len(fns)), W, H))
    r = subprocess.Popen([BINARY, meshes, scene], stdout=subprocess.PIPE)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                    "-i", "-", "-vf", f"tile={len(VIEWS)}x{len(names)}", "-frames:v", "1", out], stdin=r.stdout, check=True)
    r.stdout.close()
    if r.wait():
        raise SystemExit("render failed")
    meshes.unlink()


if __name__ == "__main__":
    main()
