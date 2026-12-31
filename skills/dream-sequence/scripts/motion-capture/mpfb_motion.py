"""Put captured motion on an MPFB body (game_engine rig): the one place for this.

Every tool that turns a source skeleton into our bone rotations goes through calibrate() and pose(),
so a fault found in a spine, neck or hand is fixed once. apply_bvh() is the whole job for a CMU,
100STYLE or ACCAD clip on a rig that already exists; the tools that place people their own way
(side by side, synthetic test videos, captured-video retargeting) use the pieces. Runs inside Blender.

A MAP is {target bone: (source joint, next target bone, source joint it points at)}.
"""
import bpy, math
import numpy as np
from mathutils import Matrix, Vector


def _update():
    bpy.context.view_layer.update()


def body_map(hips, spine, chest, neck, head, sides):
    """A MAP from a source's joint names. sides: {"l": (collar, upper arm, forearm, hand, thigh, shin, foot), "r": ...}."""
    m = {"pelvis": (hips, "spine_02", spine[0]), "spine_01": (spine[0], "spine_02", spine[1]),
         "spine_02": (spine[1], "spine_03", chest), "spine_03": (chest, "neck_01", neck),
         "neck_01": (neck, "head", head), "head": (head, None, None)}
    for s, (clav, ua, la, hand, thigh, calf, foot) in sides.items():
        m |= {f"clavicle_{s}": (clav, f"upperarm_{s}", ua), f"upperarm_{s}": (ua, f"lowerarm_{s}", la),
              f"lowerarm_{s}": (la, f"hand_{s}", hand), f"hand_{s}": (hand, None, None),
              f"thigh_{s}": (thigh, f"calf_{s}", calf), f"calf_{s}": (calf, f"foot_{s}", foot),
              f"foot_{s}": (foot, None, None)}
    return m


def _sides(*parts):
    return {s: tuple(side + p for p in parts) for s, side in (("l", "Left"), ("r", "Right"))}


def mhr_map(name):
    """The captured video body. name(standard joint name) gives the name in the file being read."""
    m = body_map("Hips", ("Spine1", "Spine2"), "Chest", "Neck1", "Head",
                 _sides("Shoulder", "Arm", "ForeArm", "Hand", "Leg", "Shin", "Foot"))
    return {tb: (name(sb), tc, name(sch) if sch else None) for tb, (sb, tc, sch) in m.items()}


SKELETONS = {
    "cmu": body_map("Hips", ("LowerBack", "Spine"), "Spine1", "Neck", "Head",
                    _sides("Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot"))
    | {"pelvis": ("Hips", "spine_02", "Spine"),        # LowerBack and Neck have no length:
       "spine_03": ("Spine1", "neck_01", "Neck1"),     # aim past them
       "neck_01": ("Neck1", "head", "Head")},          # and take the neck's turn from the bone that has one
    "100style": body_map("Hips", ("Chest", "Chest2"), "Chest4", "Neck", "Head",
                         _sides("Collar", "Shoulder", "Elbow", "Wrist", "Hip", "Knee", "Ankle")),
    "accad": body_map("root", ("lowerback", "upperback"), "thorax", "neck", "head", {
        s: tuple(s + p for p in ("shoulderjoint", "humerus", "radius", "hand", "femur", "tibia", "foot"))
        for s in ("l", "r")}),
}


# 100STYLE's head and neck at zero rotation are not level. Degrees to raise each, one constant for the
# library's one skeleton. The head is raised to put the Neutral_FW walk's face about 4 degrees below
# level; the neck is raised so it keeps about half its forward bend over the chest (about 10 of the
# source's 19 degrees), which leaves the head to hold the rest.
RAISE = {"100style": {"neck_01": 27, "head": 21}}


# The capture skeletons and MPFB both rest upright, but place their spine joints differently (the video body's
# pelvis segment rests 28 degrees further back than MPFB's, its upper chest 26 further forward). Pointing these
# bones where the source's point bends the body into a hunch (upper back 11 to 14 degrees forward on CMU walks);
# they copy the source's turn from rest instead.
UPRIGHT = {"pelvis", "spine_01", "spine_02", "spine_03", "neck_01"}


def facing(S, lhip, rhip):
    """Source rest pose into world, turned to face as the MPFB rest pose does.

    Calibrating after turning the clip to its first frame twists the body by however far that frame
    has turned from rest.
    """
    M0 = S.matrix_world.to_3x3().normalized()
    across = M0 @ (S.data.bones[lhip].head_local - S.data.bones[rhip].head_local)
    return Matrix.Rotation(-math.atan2(across.y, across.x), 3, "Z") @ M0


def tpose_level(S, MAP, frame, bones=("neck_01", "head")):
    """CMU's head looks down at zero rotation; "straight ahead" is its added T-pose, at `frame`."""
    bpy.context.scene.frame_set(frame)
    across = S.matrix_world @ S.pose.bones[MAP["thigh_l"][0]].head - S.matrix_world @ S.pose.bones[MAP["thigh_r"][0]].head
    turn = Matrix.Rotation(-math.atan2(across.y, across.x), 3, "Z")
    return {b: turn @ (S.matrix_world @ S.pose.bones[MAP[b][0]].matrix).to_3x3().normalized() for b in bones}


def calibrate(S, d, MAP, SW, level=None, raised=None):
    """Per target bone, the fixed turn from the source bone's world rotation to ours.

    d is the target's rest bones, SW the source's rest into world (see facing), level from tpose_level,
    raised {bone: degrees} to lift a source's low head.
    """
    rest = lambda n: S.data.bones[n].head_local
    fix, aligned = {}, {}
    for tb, (sb, tc, sch) in MAP.items():
        align = Matrix.Identity(3)
        if tc and tb not in UPRIGHT:
            align = (d[tc].head_local - d[tb].head_local).rotation_difference(SW @ (rest(sch) - rest(sb))).to_matrix()
        elif tb.startswith("hand_"):
            align = aligned["lowerarm_" + tb[-1]]
        aligned[tb] = align
        align = Matrix.Rotation(math.radians(-(raised or {}).get(tb, 0)), 3, "X") @ align
        fix[tb] = (SW @ S.data.bones[sb].matrix_local.to_3x3()).inverted() @ align @ d[tb].matrix_local.to_3x3()
    for tb, ref in (level or {}).items():
        fix[tb] = ref.inverted() @ d[tb].matrix_local.to_3x3()
    return fix


def bone_order(d, MAP):
    """The mapped bones, parents first."""
    return [b.name for b in d if b.name in MAP]


def leg_scale(S, d, MAP):
    """Our leg length over the source's."""
    rest = lambda b: S.data.bones[MAP[b][0]].head_local
    return ((d["thigh_l"].head_local - d["calf_l"].head_local).length
            + (d["calf_l"].head_local - d["foot_l"].head_local).length) \
        / ((rest("thigh_l") - rest("calf_l")).length + (rest("calf_l") - rest("foot_l")).length)


def pose(rig, S, MAP, fix, order):
    """Turn rig's mapped bones to the source's current frame. Quaternion rotation mode is assumed."""
    W = S.matrix_world.copy()
    for tb in order:
        p = rig.pose.bones[tb]
        R = (W @ S.pose.bones[MAP[tb][0]].matrix).to_3x3().normalized() @ fix[tb]
        _update()
        p.matrix = Matrix.Translation(p.head) @ R.to_4x4()
    _update()


def apply_bvh(rig, path, start=0.0, seconds=None, at=(0, 0), ground=0.0):
    """Bake a BVH clip onto rig. The first frame faces -Y and stands at `at`.

    Returns (frames, report). Feet are not re-pinned: expect a little sliding.
    """
    sc = bpy.context.scene
    fps = sc.render.fps
    before = set(bpy.data.objects)
    bpy.ops.import_anim.bvh(filepath=path, update_scene_fps=False, use_fps_scale=True,
                            update_scene_duration=False)
    S = next(o for o in set(bpy.data.objects) - before if o.type == "ARMATURE")
    kind = next(k for k, m in SKELETONS.items()
                if all(v[0] in S.data.bones for v in m.values()))
    MAP = SKELETONS[kind]
    a0, a1 = S.animation_data.action.frame_range
    first = int(math.ceil(a0)) + (1 if kind == "cmu" else 0)      # CMU adds a T-pose
    f0 = first + int(start * fps)
    f1 = int(a1) if seconds is None else min(int(a1), f0 + int(seconds * fps) - 1)
    head = lambda n: S.matrix_world @ S.pose.bones[n].head
    d = rig.data.bones
    rest = lambda n: S.data.bones[n].head_local
    lthigh, rthigh = MAP["thigh_l"][0], MAP["thigh_r"][0]
    SW = facing(S, lthigh, rthigh)
    level = tpose_level(S, MAP, int(a0)) if kind == "cmu" else None
    sc.frame_set(f0)
    lat = head(lthigh) - head(rthigh)
    S.matrix_world = Matrix.Rotation(-math.atan2(lat.y, lat.x), 4, "Z") @ S.matrix_world
    _update()
    k = leg_scale(S, d, MAP)
    fix = calibrate(S, d, MAP, SW, level, RAISE.get(kind))
    order = bone_order(d, MAP)

    feet = [MAP[b][0] for b in ("foot_l", "foot_r")]
    feet += [MAP[b][2] or MAP[b][0] for b in ("calf_l", "calf_r")]
    feet += [c.name for n in feet for c in S.pose.bones[n].children_recursive]
    low, hips = [], []
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        low.append(min(head(n).z for n in feet))
        hips.append(head(MAP["pelvis"][0]).copy())
    floor = float(np.percentile(low, 5))
    sole = min(d["ball_l"].head_local.z, d["ball_r"].head_local.z)
    foot_rest = min(d["foot_l"].head_local.z, d["foot_r"].head_local.z)

    for tb in order:
        rig.pose.bones[tb].rotation_mode = "QUATERNION"
    for n, f in enumerate(range(f0, f1 + 1)):
        sc.frame_set(f)
        rig.location = (0, 0, 0)
        pose(rig, S, MAP, fix, order)
        xy = (Vector((hips[n].x, hips[n].y)) - Vector((hips[0].x, hips[0].y))) * k + Vector(at)
        ph = rig.pose.bones["pelvis"].head
        lowest = min(rig.pose.bones[b].head.z for b in ("foot_l", "foot_r"))
        lift = max(min(head(MAP[b][0]).z for b in ("foot_l", "foot_r")) - floor, 0)
        src_ankle = max(float(np.percentile(
            [low[n]], 50)) - floor, 0)
        rig.location = (xy.x - ph.x, xy.y - ph.y, 0)
        _update()
        ankle = min(rig.pose.bones[b].head.z for b in ("foot_l", "foot_r"))
        toe = min(rig.pose.bones[b].head.z for b in ("ball_l", "ball_r"))
        # stand on whichever is lower, ankle or toe, plus the source's own jump height
        rig.location.z = ground - min(ankle - foot_rest, toe - sole) + src_ankle * k
        rig.keyframe_insert("location", frame=n + 1)
        for tb in order:
            rig.pose.bones[tb].keyframe_insert("rotation_quaternion", frame=n + 1)
        rig.pose.bones["pelvis"].keyframe_insert("location", frame=n + 1)
    N = f1 - f0 + 1

    err = []
    for n in range(0, N, 5):
        sc.frame_set(f0 + n)
        a = head(lthigh) - head(rthigh)
        sc.frame_set(n + 1)
        z = rig.matrix_world @ rig.pose.bones["thigh_l"].head - rig.matrix_world @ rig.pose.bones["thigh_r"].head
        err.append(abs(math.degrees(a.xy.angle_signed(z.xy, 0))))
    gaze = []
    for n in range(0, N, 3):
        sc.frame_set(n + 1)
        v = rig.pose.bones["head"].matrix.to_3x3() @ d["head"].matrix_local.to_3x3().inverted() \
            @ Vector((0, -1, 0))
        gaze.append(math.degrees(math.asin(max(-1, min(1, v.normalized().z)))))
    balls = []
    for n in range(N):
        sc.frame_set(n + 1)
        balls.append([tuple(rig.matrix_world @ rig.pose.bones[b].head) for b in ("ball_l", "ball_r")])
    balls = np.array(balls)
    step = np.linalg.norm(np.diff(balls[:, :, :2], axis=0), axis=2) * 100      # cm per frame
    down = (balls[1:, :, 2] < sole + .02) & (balls[:-1, :, 2] < sole + .02)
    slide = np.median(step[down]) if down.any() else float("nan")
    data = S.data
    bpy.data.objects.remove(S)
    bpy.data.armatures.remove(data)
    sc.frame_set(1)
    return N, f"{kind} scale {k:.4f}, hip facing error median {np.median(err):.1f} worst {max(err):.1f} deg, " \
        f"face above level median {np.median(gaze):.0f} deg, " \
        f"planted foot slides {slide:.1f} cm/frame median (body moves {np.median(np.linalg.norm(np.diff(balls.mean(1)[:, :2], axis=0), axis=1)) * 100:.1f})"
