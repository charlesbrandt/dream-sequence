#!/usr/bin/env python3
"""Export shots to .blend files, one each, for review and editing.

  python3 export_blend.py                  all shots: ../renders/blockout/NN-slug.blend
  python3 export_blend.py --shot 06        one shot
  JAMES_DOOR=arch python3 export_blend.py --shot 02    ../renders/blockout/02-the-doors.arch-door.blend

The set, actors, camera and lights are staged by shots.py, exactly as render.py
stages them, and keyed on every frame. In shot 02 James is the live rig from
build/<rig>/james.blend; his head, which the rig does not model, follows the baked
head motion. Running this again overwrites the .blend files (Blender keeps one
backup of each as .blend1).
"""
import os
import argparse
import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np

import shots
from lib import BUILD, HERE, T, Assets, Stage, cat_head

FPS, WIDTH = 24, 1152


class Recorder(Stage):
    """A stage that also remembers what each placed part was."""

    def __init__(self, assets, names):
        super().__init__(assets)
        self.names, self.parts, self.head = names, [], None

    def put(self, part, m=None, color=None, group=None, pattern=None, alpha=1.0, flags=0):
        _, base, _ = self.a.parts[part]
        m = np.eye(4) if m is None else m
        dents = []  # dent lines just before this one apply to it alone
        for line in reversed(self.lines):
            if not line.startswith("dent "):
                break
            dents[:0] = [float(v) for v in line.split()[1:]]
        self.parts.append(dict(label=self._thing or "other", part=part, mesh=self.names[part], m=m,
                               color=base if color is None else color, alpha=alpha, flags=flags,
                               head=self.head is not None, dents=dents))
        super().put(part, m, color, group, pattern, alpha, flags)
        _, _, used_group, used_pattern = self.lines[-1].split()[:4]
        self.parts[-1].update(group=int(used_group), pattern=int(used_pattern))


class RiggedHead:
    """Stands in for walkcat.Walker: the body comes from the rig, only the head is staged."""

    def __init__(self, walker):
        self.head_at, self.base = walker.head, None

    def __call__(self, st, base, t, eyes=1.0):
        self.base = base
        st.head = base @ self.head_at[min(round(t * FPS), len(self.head_at) - 1)]
        with st.entity("james"):
            cat_head(st, st.head @ T(0.205, 0, 0.315), eyes=eyes)


def merge(order, keys):
    """Adds this frame's new keys to the running draw order, each after its predecessor."""
    at = 0
    for key in keys:
        if key in order[at:]:
            at = order.index(key, at) + 1
        elif key not in order:
            order.insert(at, key)
            at += 1


def export(slug, secs, fn):
    assets = Assets(build=False)
    shots.prepare(assets, [slug])  # bakes the walk if the rig changed
    rigged = None
    shot = slug[:2]
    if shot in shots.RIGGED:
        shots.ACTORS[shot] = rigged = RiggedHead(shots.ACTORS[shot])
    names = {part: part for part in assets.parts}
    frames = round(secs * FPS)

    objects, order, cameras, lights = {}, [], [], []
    for i in range(frames):
        st = Recorder(assets, names)
        c = fn(st, i / FPS)
        seen, keys = Counter(), []
        for p in st.parts:
            m = p["m"]
            if p["head"] and p["label"] == "james":
                # head parts are fixed to the head, so that is what identifies them
                where = tuple(np.round(np.linalg.inv(st.head) @ m, 4).ravel())
            else:
                where = ()
            key = (p["label"], p["part"], tuple(np.round(p["color"], 3)), p["alpha"], p["flags"], where)
            seen[key] += 1
            key = (key, seen[key])
            keys.append(key)
            ob = objects.setdefault(key, dict(
                label=p["label"], part=p["part"], color=[float(v) for v in p["color"]],
                alpha=p["alpha"], flags=p["flags"], frames={}, groups={}, patterns={}, dents={}))
            ob["frames"][i] = [float(v) for v in m[:3].ravel()]
            ob["groups"][i], ob["patterns"][i] = p["group"], p["pattern"]
            if p["dents"]:
                ob["dents"][i] = p["dents"]
        merge(order, keys)
        cameras.append(dict(eye=c["eye"], target=c["target"], fov=c["fov"]))
        lights.append({k: c[k] for k in ("sun_dir", "sun", "amb", "shadow", "lamps")})
    if len({len(f["lamps"]) for f in lights}) > 1:
        raise SystemExit(f"{slug}: the number of lamps changes during the shot; not handled")
    for n, key in enumerate(order):
        objects[key]["order"] = n

    used = sorted({o["part"] for o in objects.values()})
    arrays = {}
    for part in used:
        pos, nrm, idx = assets.meshes[assets.parts[part][0]]
        arrays.update({f"{part}:pos": pos, f"{part}:nrm": nrm, f"{part}:idx": idx})
    work = BUILD / "export" / slug
    work.mkdir(parents=True, exist_ok=True)
    np.savez(work / "parts.npz", **arrays)
    (work / "shot.json").write_text(json.dumps(dict(
        fps=FPS, frames=frames, size=[WIDTH, WIDTH * 2 // 3], objects=[objects[k] for k in order],
        cameras=cameras, lights=lights,
        james=None if rigged is None else [float(v) for v in rigged.base.ravel()])))

    out = HERE.parent / f"renders/blockout/{slug}{shots.variant(slug)}.blend"
    out.parent.mkdir(parents=True, exist_ok=True)
    exe = os.environ.get("BLENDER") or shutil.which("blender") or "blender"
    subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "1",
                    "--python", HERE / "blender/import_shot.py", "--", work, BUILD / shots.RIGGED.get(shot, "walk") / "james.blend", out], check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shot", help="slug prefix, e.g. 06")
    args = ap.parse_args()
    chosen = [s for s in shots.SHOTS if not args.shot or s[0].startswith(args.shot)]
    if not chosen:
        raise SystemExit(f"no shot matches {args.shot}")
    Assets()  # builds the shapes once
    for shot in chosen:
        export(*shot)


if __name__ == "__main__":
    main()
