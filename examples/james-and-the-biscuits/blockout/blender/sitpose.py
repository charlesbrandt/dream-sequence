"""The skinned James sitting, posed from the walking cat's skeleton. An alternative to sit.py.

  blender --background --factory-startup --python blender/sitpose.py -- OUT_DIR

Writes OUT_DIR/james.blend and OUT_DIR/frames.npz as sit.py does, in cat_sitting's frame:
facing +X, rump on z=0. Head and tail are staged by cat_sitting. Running this again
overwrites james.blend.
"""
import sys
from pathlib import Path

from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pose  # noqa: E402
import rig_james as rj  # noqa: E402
import sit  # noqa: E402

PELVIS = Vector((-0.095, 0, 0.055))
CURL = 0.83  # a rounded back is shorter end to end than the standing one
SPINE = (("pelvis", 66), ("spine", 52), ("chest", 49))  # degrees above straight ahead
HEAD_AT = Vector((0.058, 0, 0.315))


def build_skin():
    skin, rig = pose.rigged()
    a = PELVIS
    for name, deg in SPINE:
        b = pose.along(a, CURL * pose.length(rig, name), deg)
        pose.place(rig, name, a, b)
        a = b
    pose.place(rig, "neck", a, HEAD_AT)
    head = rj.SPINE["head"]
    pose.place(rig, "head", HEAD_AT, HEAD_AT + Vector((head[1][0] - head[0][0], 0, head[1][1] - head[0][1])))
    for side, s in rj.SIDES:
        rest = lambda p: (p[0], p[1] * s, p[2])
        # front legs straight down under the shoulders
        shoulder = pose.carried(rig, "chest", rest(rj.FRONT["shoulder"]))
        wrist, toe = Vector((0.086, s * 0.037, 0.030)), Vector((0.118, s * 0.037, 0.013))
        elbow = pose.bend(shoulder, wrist, pose.length(rig, f"upperarm.{side}"), pose.length(rig, f"forearm.{side}"), (-1, 0, 0))
        for name, x, y in (("upperarm", shoulder, elbow), ("forearm", elbow, wrist), ("forepaw", wrist, toe)):
            pose.place(rig, f"{name}.{side}", x, y)
        # hind legs folded, the whole foot flat on the floor beside the front paws
        hip = pose.carried(rig, "pelvis", rest(rj.HIND["hip"]))
        hock, tip = Vector((-0.036, s * 0.096, 0.022)), Vector((0.046, s * 0.102, 0.015))
        knee = pose.bend(hip, hock, pose.length(rig, f"thigh.{side}"), pose.length(rig, f"shank.{side}"), (1, s * 0.6, 0.0))
        for name, x, y in (("thigh", hip, knee), ("shank", knee, hock), ("hindpaw", hock, tip)):
            pose.place(rig, f"{name}.{side}", x, y)
    for pb in rig.pose.bones:
        if pb.name.endswith(".L") or pb.name in rj.SPINE:
            print("joint", pb.name, [round(v, 3) for v in pb.head], [round(v, 3) for v in pb.tail])
    for pb in rig.pose.bones:
        rest_len = pb.bone.length
        if abs((pb.tail - pb.head).length / rest_len - 1) > 0.15:
            print(f"stretched: {pb.name} {(pb.tail - pb.head).length / rest_len:.2f}")

    def corrections(bm):
        """The thigh bunches as it folds; a skeleton alone only bends it, and it looks thin."""
        for side, s in rj.SIDES:
            thigh = rig.pose.bones[f"thigh.{side}"]
            c = thigh.head.lerp(thigh.tail, 0.45) + Vector((-0.004, s * 0.014, 0.004))
            rj.ellipsoid(bm, c, (0.080, 0.044, 0.070))

    skin, coat = pose.fused(skin, corrections, floor=0.0)
    build_skin.coat = coat
    return skin


if __name__ == "__main__":
    sit.still(build_skin, lambda co: build_skin.coat(co))
