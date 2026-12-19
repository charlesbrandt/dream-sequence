"""The skinned James kneading: same skin and skeleton as the walk, crouched, front paws alternating.

  blender --background --factory-startup --python blender/knead.py -- OUT_DIR

Writes OUT_DIR/james.blend (open it to look at the rig) and OUT_DIR/frames.npz in
the walk's format, in the cat's own frame: facing +X, paws on z=0. Where he is
stays in shots.py; the rock of his body is part of this motion. Running this again
overwrites james.blend, including any hand edits.
"""
import sys
from math import pi, radians, sin
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import rig_james as rj  # noqa: E402

OUT = rj.OUT
FPS, SECONDS = 24, 9.5  # the length of shot 06
HZ = 1.0                # KNEAD_HZ in shots.py
CROUCH = 0.032


def animate(rig, targets):
    turn, contact, front_j, hind_j = rj.turn, rj.CONTACT, rj.FRONT, rj.HIND
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 0, round(SECONDS * FPS) - 1
    for i in range(scene.frame_end + 1):
        t = i / FPS
        w = sin(2 * pi * HZ * t)                         # >0: left paw up, right paw pressing
        slow = sin(2 * pi * HZ / 2 * t)
        breathe = sin(2 * pi * 0.45 * t)

        rig.location = (0, 0.006 * w, 0)
        rig.keyframe_insert("location", frame=i)

        # weight goes onto the pressing paw: the shoulders dip and roll toward it
        turn(rig, "pelvis", move=(0, 0.004 * w, -CROUCH), roll=2.0 * w, yaw=1.5 * w)
        turn(rig, "spine", pitch=-1.5 + 0.6 * breathe, yaw=-1.5 * w)
        turn(rig, "chest", move=(0, 0, -0.004 * abs(w)), roll=4.0 * w, pitch=-2.0 - 1.0 * abs(w))

        head = targets["head"]
        rest = rig.data.bones["head"]
        head.location = rest.head_local + Vector((0.010, 0.006 * (slow + w), -CROUCH + 0.008 + 0.006 * abs(w)))
        spin = (Matrix.Rotation(radians(5 * slow), 3, "X") @ Matrix.Rotation(radians(4 - 2 * abs(w)), 3, "Y"))
        head.rotation_euler = (spin @ rest.matrix_local.to_3x3()).to_euler()
        head.keyframe_insert("location", frame=i)
        head.keyframe_insert("rotation_euler", frame=i)

        # a slow sweep of the tail, twice, as in shots.py
        u = min(max((t - 2.2) / 3.0, 0.0), 1.0)
        sweep = sin(2 * pi * u * u * (3 - 2 * u))
        for k in range(len(rj.TAIL) - 1):
            turn(rig, f"tail{k}", yaw=9.0 * sweep * (0.4 + 0.2 * k), pitch=-3.0 + 0.8 * k)

        for side, s in rj.SIDES:
            for end in "FB":
                key = end + side
                lift, press = 0.0, 0.0
                if end == "F":
                    mine = w if side == "L" else -w
                    lift, press = max(mine, 0.0), max(-mine, 0.0)
                joint, toe = (front_j["wrist"], front_j["toe"]) if end == "F" else (hind_j["hock"], hind_j["toe"])
                base = Vector((contact[end] + (0.022 if end == "F" else 0.0), s * 0.052,
                               0.050 * lift - 0.022 * press))
                to_toe = Vector((toe[0] - contact[end], 0, toe[2]))
                sole = Vector((joint[0] - toe[0], 0, joint[2] - toe[2]))
                pivot = base + to_toe + sole
                bend = Matrix.Rotation(radians(38 * lift - 8 * press), 3, "Y")  # the lifted paw curls under
                ankle, tip = targets[key]
                ankle.location, tip.location = pivot, pivot - bend @ sole
                ankle.keyframe_insert("location", frame=i)
                tip.keyframe_insert("location", frame=i)
                top = f"{'upperarm' if end == 'F' else 'thigh'}.{side}"
                turn(rig, top, move=(0.004 * lift if end == "F" else 0.0, 0,
                                     -0.008 * press + 0.006 * lift - (0.006 if end == "F" else 0.0)))
                rig.pose.bones[top].keyframe_insert("location", frame=i)
        for pb in rig.pose.bones:
            if pb.name.split(".")[0] in ("upperarm", "forearm", "thigh", "shank", "forepaw", "hindpaw"):
                continue
            pb.keyframe_insert("location", frame=i)
            pb.keyframe_insert("rotation_quaternion", frame=i)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    skin = rj.build_skin()
    rig = rj.build_skeleton()
    rj.bind(skin, rig)
    targets = rj.add_targets(rig)
    animate(rig, targets)
    rj.export(skin, rig)
    rj.save(skin)


main()
