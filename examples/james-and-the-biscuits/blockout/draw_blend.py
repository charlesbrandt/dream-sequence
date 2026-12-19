#!/usr/bin/env python3
"""Draw a shot's .blend with the ink renderer, edits made in Blender included.

  python3 draw_blend.py ../renders/blockout/02-the-doors.blend
      -> ../renders/blockout/02-the-doors.from-blend.mp4
  python3 draw_blend.py --all
      -> one film per shot from its NN-slug.blend, and james-blockout.from-blend.mp4
  python3 draw_blend.py --compare --all
      how far each file's picture is from what shots.py stages now

The .blend files come from export_blend.py. The overlap check is not run on them.
"""
import os
import argparse
import shutil
import subprocess
from pathlib import Path

import numpy as np

from lib import BUILD, HERE, Assets
from render import BAND, BINARY, OUT, captions, encode_shot, join, scene_text, title_card
from shots import SHOTS, prepare


def dump(blend):
    """Writes the .blend as the renderer's mesh and scene files. Returns their folder."""
    work = BUILD / "from-blend" / blend.stem
    work.mkdir(parents=True, exist_ok=True)
    exe = os.environ.get("BLENDER") or shutil.which("blender") or "blender"
    subprocess.run([exe, "--background", "--factory-startup", blend, "--python-exit-code", "1",
                    "--python", HERE / "blender/dump_ink.py", "--", work], check=True, stdout=subprocess.DEVNULL)
    return work


def pixels(meshes, scene):
    """Every frame the renderer draws for a scene file, one at a time."""
    with scene.open() as f:
        w, h = map(int, f.readline().split()[1:])
    proc = subprocess.Popen([BINARY, meshes, scene], stdout=subprocess.PIPE)
    while frame := proc.stdout.read(w * h * 3):
        yield np.frombuffer(frame, np.uint8).astype(np.int16)
    if proc.wait():
        raise SystemExit(f"{scene}: render failed")


def compare(blend, work):
    """Draws the .blend and shots.py's own staging, and prints how far apart the pictures are."""
    slug = blend.stem.split(".")[0]
    secs, fn = next((s, f) for name, s, f in SHOTS if name == slug)
    w, h, n, fps = map(int, (work / "info").read_text().split())
    assets = Assets(build=False)
    prepare(assets, [slug])
    assets.write(work / "direct.meshes.bin")
    (work / "direct.scene").write_text(scene_text(assets, fn, [i / fps for i in range(round(secs * fps))], w, h))
    means, changed = [], []
    direct = pixels(work / "direct.meshes.bin", work / "direct.scene")
    for a, b in zip(direct, pixels(work / "meshes.bin", work / "scene"), strict=True):
        diff = np.abs(a - b)
        means.append(diff.mean())
        changed.append((diff.reshape(-1, 3).max(axis=1) > 16).mean())
    worst = int(np.argmax(means))
    print(f"{blend.stem}: {len(means)} frames, mean difference {np.mean(means):.3f}/255, worst frame {worst} "
          f"at {means[worst]:.3f}; most pixels off by more than 16 in one frame: {max(changed) * 100:.2f}%",
          flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blend", type=Path, nargs="*")
    ap.add_argument("--all", action="store_true", help="the ten shots' own files, not the door variants")
    ap.add_argument("--compare", action="store_true",
                    help="measure the difference from shots.py's staging instead of writing a film")
    ap.add_argument("--name", default="james-blockout.from-blend", help="file name of the joined film")
    args = ap.parse_args()
    if args.all == bool(args.blend):
        ap.error("give .blend files, or --all")
    if args.all:
        args.blend = [OUT / f"{s[0]}.blend" for s in SHOTS]
        if missing := [b.name for b in args.blend if not b.exists()]:
            raise SystemExit(f"not exported: {', '.join(missing)}")
    OUT.mkdir(parents=True, exist_ok=True)
    films = {}
    for blend in (b.resolve() for b in args.blend):
        work = dump(blend)
        if args.compare:
            compare(blend, work)
            continue
        w, h, n, fps = map(int, (work / "info").read_text().split())
        out = OUT / f"{blend.stem}.from-blend.mp4"
        slug = blend.stem.split(".")[0]
        encode_shot(out, work / "meshes.bin", work / "scene", (w, h, round(BAND * w / 1152 / 2) * 2), n, fps,
                    "beauty", captions()[slug])
        films[slug] = out, (w, h, fps)
        print(out, flush=True)

    if all(s[0] in films for s in SHOTS):  # the whole film
        parts = [title_card(*films[SHOTS[0][0]][1])] + [films[s[0]][0] for s in SHOTS]
        print(join(parts, OUT / f"{args.name}.mp4"))


if __name__ == "__main__":
    main()
