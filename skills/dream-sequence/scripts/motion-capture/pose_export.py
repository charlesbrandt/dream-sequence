"""Export an armature's rest pose and posed frames to .npz, for pose_check.py. Runs inside Blender.

    blender -b --factory-startup --python-exit-code 1 --python pose_export.py -- --blend IN.blend OUT.npz
    blender -b --factory-startup --python-exit-code 1 --python pose_export.py -- --bvh IN.bvh OUT.npz [--rest-only]

Reads only: a .blend is opened and never saved. A BVH is imported into a new scene. The armature is the one
with the most bones that has an action (or the one named by --armature). Frames are the action's frame range
(or --frames A:B). --rest-only writes the rest pose as a single frame, for the natural-rest baseline.

Output arrays (armature space, Blender's Z up; Y is each bone's own axis from head to tail):
    names (B,) str, parent (B,) int (-1 for roots), rest_head (B,3), rest_rot (B,3,3),
    frames (F,) int, posed_head (F,B,3), posed_rot (F,B,3,3)
rest_rot and posed_rot are the bone's frame as a matrix whose columns are its X, Y and Z axes in armature space.
"""
import argparse, sys

import bpy
import numpy as np


def arg_parser():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--blend")
    src.add_argument("--bvh")
    ap.add_argument("--out", required=False)
    ap.add_argument("--armature", default=None)
    ap.add_argument("--frames", default=None, help="A:B, default the action's range")
    ap.add_argument("--rest-only", action="store_true")
    ap.add_argument("out_positional", nargs="?")
    return ap


def pick_armature(name=None):
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if name:
        return next(o for o in arms if o.name == name)
    arms.sort(key=lambda o: (o.animation_data is not None and o.animation_data.action is not None, len(o.data.bones)),
              reverse=True)
    if not arms:
        raise SystemExit("no armature in the file")
    return arms[0]


def export(rig, out, frames, rest_only):
    bones = list(rig.data.bones)
    names = [b.name for b in bones]
    index = {n: i for i, n in enumerate(names)}
    parent = np.array([index[b.parent.name] if b.parent else -1 for b in bones], dtype=int)
    rest_head = np.array([tuple(b.head_local) for b in bones], dtype=float)
    rest_rot = np.array([np.array(b.matrix_local.to_3x3()) for b in bones], dtype=float)
    sc = bpy.context.scene
    if rest_only:
        frames = [sc.frame_current]
        posed_head = rest_head[None].copy()
        posed_rot = rest_rot[None].copy()
    else:
        posed_head, posed_rot = [], []
        for f in frames:
            sc.frame_set(f)
            bpy.context.view_layer.update()
            pbs = [rig.pose.bones[n] for n in names]
            posed_head.append([tuple(pb.matrix.translation) for pb in pbs])
            posed_rot.append([np.array(pb.matrix.to_3x3()) for pb in pbs])
        posed_head = np.array(posed_head, dtype=float)
        posed_rot = np.array(posed_rot, dtype=float)
    np.savez(out, names=np.array(names), parent=parent, rest_head=rest_head, rest_rot=rest_rot,
             frames=np.array(list(frames), dtype=int), posed_head=posed_head, posed_rot=posed_rot)
    print(f"exported {len(names)} bones, {len(frames)} frames to {out}")


def main():
    args = arg_parser().parse_args(sys.argv[sys.argv.index("--") + 1:])
    out = args.out or args.out_positional
    if not out:
        raise SystemExit("give an output .npz")
    if args.blend:
        bpy.ops.wm.open_mainfile(filepath=args.blend)
    else:
        before = set(bpy.data.objects)
        bpy.ops.import_anim.bvh(filepath=args.bvh, update_scene_fps=False, update_scene_duration=False)
        bpy.context.view_layer.update()
        # keep the imported armature only; the BVH is read, not edited
        new = set(bpy.data.objects) - before
        bpy.context.scene.frame_set(bpy.context.scene.frame_start)
        assert new, "BVH import created nothing"
    rig = pick_armature(args.armature)
    act = rig.animation_data.action if rig.animation_data else None
    if args.frames:
        a, b = (int(x) for x in args.frames.split(":"))
        frames = range(a, b + 1)
    elif act is not None:
        frames = range(int(act.frame_range[0]), int(act.frame_range[1]) + 1)
    else:
        frames = [bpy.context.scene.frame_current]
    if args.rest_only:
        # the rest pose: every bone's pose at identity, so the posed frame equals the rest
        for pb in rig.pose.bones:
            pb.location = (0, 0, 0)
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.scale = (1, 1, 1)
    export(rig, out, frames, args.rest_only)


if __name__ == "__main__":
    main()
