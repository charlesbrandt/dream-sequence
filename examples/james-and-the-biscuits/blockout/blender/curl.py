"""The skinned James asleep in a ring: one still body on a flat base.

  blender --background --factory-startup --python blender/curl.py -- OUT_DIR

Writes OUT_DIR/james.blend and OUT_DIR/frames.npz as sit.py does, in
cat_curled's frame: resting on z=0, the camera side at -Y, the chin at +X. The
head, tail and breathing are staged by cat_curled in lib.py. Running this again
overwrites james.blend.
"""
import sys
from pathlib import Path

import bmesh
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig_james as rj  # noqa: E402
import sit  # noqa: E402


def build_skin():
    bm = bmesh.new()
    # the spine lies round a ring: rump at the front left, over the back, neck at the front right
    for a, b, ra, rb in (((-0.075, -0.045), (-0.090, 0.025), 0.066, 0.078),
                         ((-0.090, 0.025), (-0.030, 0.068), 0.078, 0.076),
                         ((-0.030, 0.068), (0.050, 0.060), 0.076, 0.068),
                         ((0.050, 0.060), (0.098, 0.005), 0.068, 0.058),
                         ((0.098, 0.005), (0.105, -0.075), 0.058, 0.040)):
        rj.capsule(bm, (*a, ra * 0.92), (*b, rb * 0.92), ra, rb)
    rj.ellipsoid(bm, (-0.010, 0.018, 0.075), (0.115, 0.095, 0.095))    # the ribs, filling the ring
    rj.ellipsoid(bm, (-0.068, -0.052, 0.062), (0.074, 0.058, 0.066))   # haunch
    rj.capsule(bm, (-0.070, -0.095, 0.022), (0.000, -0.112, 0.018), 0.025, 0.019)  # folded hind leg
    rj.ellipsoid(bm, (0.005, -0.112, 0.018), (0.034, 0.025, 0.019))    # hind paw
    rj.ellipsoid(bm, (0.088, 0.000, 0.078), (0.048, 0.052, 0.062))     # shoulder
    for x, y in ((0.088, -0.130), (0.135, -0.108)):                    # front paws under the chin
        rj.capsule(bm, (0.085, -0.050, 0.038), (x, y, 0.020), 0.026, 0.018)
        rj.ellipsoid(bm, (x, y, 0.020), (0.028, 0.031, 0.020))
    return sit.fuse(bm, floor=0.0)


def paint(co):
    """Coat colour for each vertex: 0 orange, 1 dark, 2 cream."""
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    rng = np.random.default_rng(3)
    # stripes cross the back, fanning from a point well in front so they never meet on top
    round_ = np.arctan2(y + 0.150, x - 0.010)
    wob = np.sin(z * 55 + x * 30) * 0.6 + rng.normal(0, 0.05, len(x))
    kind = np.zeros(len(x), np.int8)
    hip = np.sqrt((x + 0.050) ** 2 + (y + 0.085) ** 2 + (z - 0.020) ** 2)  # from the knee
    thigh = (hip < 0.098) & (y < -0.045)
    kind[(np.sin(round_ * 24 + wob) > 0.50) & (z > 0.075) & ~thigh] = 1
    kind[thigh & (np.sin(hip * 190 + wob * 0.5) > 0.55) & (hip > 0.040)] = 1
    for px, py in ((0.088, -0.130), (0.135, -0.108), (0.010, -0.112)):  # cream feet
        kind[((x - px) ** 2 + (y - py) ** 2 < 0.033 ** 2) & (z < 0.048)] = 2
    return kind


if __name__ == "__main__":
    sit.still(build_skin, paint)
