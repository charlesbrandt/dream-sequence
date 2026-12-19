"""The rigged James, walking or kneading, as an actor for the ink renderer.

Blender builds and animates him (rig_james.py, knead.py); this loads the baked frames,
building them first if the rig or gait code is newer.
"""
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np

from lib import BUILD, T, cat_head

HERE = Path(__file__).resolve().parent
FPS = 24
# what each rig bakes: the script, then everything whose change means baking again
RIGS = {"walk": ("rig_james.py", "gait.py"), "knead": ("knead.py", "rig_james.py"),
        "sit": ("sit.py", "rig_james.py"),
        "sitpose": ("sitpose.py", "pose.py", "sit.py", "rig_james.py"),
        "curl": ("curl.py", "sit.py", "rig_james.py")}
COATS = ((0.95, 0.64, 0.24), (0.74, 0.36, 0.09), (0.98, 0.93, 0.82))


def baked(rig):
    """The folder a rig bakes into: frames.npz to draw, james.blend to look at."""
    return BUILD / rig


def bake(rig):
    sources = [HERE / name for name in RIGS[rig]]
    frames = baked(rig) / "frames.npz"
    if frames.exists() and all(s.stat().st_mtime < frames.stat().st_mtime for s in sources):
        return
    exe = os.environ.get("BLENDER") or shutil.which("blender") or "blender"
    subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "1",
                    "--python", sources[0], "--", baked(rig)], check=True, stdout=subprocess.DEVNULL)


class Walker:
    def __init__(self, assets, rig="walk"):
        """Registers every frame's body: split by coat colour to draw, whole to check."""
        if rig == "sit" and os.environ.get("JAMES_SIT") == "posed":
            rig = "sitpose"  # on trial: the walking cat posed, in place of sit.py's hand-built body
        bake(rig)
        walk = np.load(baked(rig) / "frames.npz")
        tris, kind = walk["tris"], walk["kind"]
        face_kind = np.array([np.bincount(kind[t], minlength=3).argmax() for t in tris])
        self.head, self.names = walk["head"], []
        for i, (pos, nrm) in enumerate(zip(walk["pos"], walk["nrm"])):
            names = []
            for k, colour in enumerate(COATS):
                used, idx = np.unique(tris[face_kind == k], return_inverse=True)
                names.append(f"{rig}{i}.{k}")
                assets.parts[names[k]] = (len(assets.meshes), colour, 0)
                assets.meshes.append((pos[used], nrm[used], idx.reshape(-1, 3).astype(np.uint32)))
            # the coat pieces are open surfaces; the overlap check takes the closed body instead
            first = assets.parts[names[0]][0]
            assets.proxy[first] = len(assets.meshes)
            assets.proxy[first + 1] = assets.proxy[first + 2] = None
            assets.meshes.append((pos, nrm, tris))
            self.names.append(names)

    def __call__(self, st, base, t, eyes=1.0):
        """Draws him at time t of the rig's motion, placed at base and facing its +X."""
        i = min(round(t * FPS), len(self.names) - 1)
        with st.entity("james"):
            g = st.group()
            for name in self.names[i]:
                st.put(name, base, group=g)
            cat_head(st, base @ self.head[i] @ T(0.205, 0, 0.315), eyes=eyes)
