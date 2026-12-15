"""Refinement: make a hand touch the body where the footage shows it touching.

A single camera places a hand well in the image plane and badly in depth, so a
hand resting on the chest comes out hovering in front of it. Given a hand and a
frame range, this moves the hand along the camera axis with two-bone IK on the
arm. The move is one smooth curve over time, capped on every frame at the point
where the first part of the hand touches the torso. Measure the result with
measure.py: a closed gap says nothing about clipping or jitter.

    blender --background --factory-startup --python-exit-code 1 --python $S/contact.py -- \
        in.glb out.glb left:302-333 [right:120-140 ...]

left/right are the dancer's own. Ranges are 30fps frames of full contact; the
ease is added outside them. Bone numbers are for the 127-bone MHR export, and
the camera axis is +Y, so run this before floor.py.
"""
import bpy, math, sys
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
src, dst, *specs = sys.argv[sys.argv.index("--") + 1:]
ARMS = {  # upper arm, forearm, hand, knuckles
    "left": (75, 76, 78, (84, 88, 92, 96)),
    "right": (39, 40, 42, (48, 52, 56, 60)),
}
EASE, MARGIN = 9, 0.004  # frames of ease; clearance kept from the skin, metres
B = lambda i: f"bone_{i:03d}"
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=src)
arm = next(o for o in sc.objects if o.type == "ARMATURE")
body = max((o for o in sc.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
pb = arm.pose.bones
dg = bpy.context.evaluated_depsgraph_get()
acts = bpy.data.actions
sc.frame_start = int(min(a.frame_range[0] for a in acts))
sc.frame_end = int(max(a.frame_range[1] for a in acts))
W = arm.matrix_world

def palm(hand, kn):
    return sum((W @ pb[B(i)].head for i in (hand, *kn)), Vector()) / (len(kn) + 1)

def smooth01(x):
    x = min(max(x, 0), 1)
    return x * x * (3 - 2 * x)

def weights_to(root, thr):
    names = {c.name for c in arm.data.bones[root].children_recursive} | {root}
    gi = {g.index for g in body.vertex_groups if g.name in names}
    return [sum(g.weight for g in v.groups if g.group in gi) > thr for v in body.data.vertices]

def push_limit(up, hand):
    """How far the hand can move along the camera axis before its first point
    touches the torso, in metres. Negative if it is already inside."""
    other = 39 if up == 75 else 75
    skip = [x or y for x, y in zip(weights_to(B(up), .15), weights_to(B(other), .15))]
    faces = [tuple(p.vertices) for p in body.data.polygons if not any(skip[i] for i in p.vertices)]
    e = body.evaluated_get(dg); m = e.to_mesh()
    co = [e.matrix_world @ v.co for v in m.vertices]; e.to_mesh_clear()
    t = BVHTree.FromPolygons(co, faces)
    best = math.inf
    for i in [i for i, x in enumerate(weights_to(B(hand), .5)) if x][::2]:
        q, n, _, _ = t.find_nearest(co[i], 0.12)
        if q is not None and (co[i] - q).dot(n) < 0:
            hit = t.ray_cast(co[i], Vector((0, -1, 0)), 0.25)
            if hit[0]:
                best = min(best, -hit[3] - MARGIN)
        else:
            hit = t.ray_cast(co[i], Vector((0, 1, 0)), 0.45)
            if hit[0]:
                best = min(best, hit[3] - MARGIN)
    return best

def solve(want, limit, radius=4):
    """A smooth curve that follows `want` and never exceeds `limit`: take the
    minimum over a window, then average over the same window."""
    n = len(want)
    cap = [min(w, l) for w, l in zip(want, limit)]
    low = [min(cap[max(i - radius, 0):i + radius + 1]) for i in range(n)]
    k = [math.exp(-.5 * (j / (radius / 2)) ** 2) for j in range(-radius, radius + 1)]
    return [sum(kk * low[min(max(i + j, 0), n - 1)] for kk, j in zip(k, range(-radius, radius + 1))) / sum(k)
            for i in range(n)]

def move_hand(up, fore, hand, shift):
    Wi = W.inverted()
    s, el, wr = (pb[B(i)].head.copy() for i in (up, fore, hand))
    goal = Wi @ (W @ wr + Vector((0, shift, 0)))
    l1, l2 = (el - s).length, (wr - el).length
    d = min(max((goal - s).length, abs(l1 - l2) + 1e-4), l1 + l2 - 1e-4)
    ang = lambda dist: math.acos(min(max((l1*l1 + l2*l2 - dist*dist) / (2*l1*l2), -1), 1))
    axis = (el - s).cross(wr - el)
    if axis.length > 1e-9:
        bend = Matrix.Rotation(ang((wr - s).length) - ang(d), 4, axis.normalized())
        pb[B(fore)].matrix = Matrix.Translation(el) @ bend @ Matrix.Translation(-el) @ pb[B(fore)].matrix
        bpy.context.view_layer.update()
    swing = (pb[B(hand)].head - s).rotation_difference(goal - s).to_matrix().to_4x4()
    pb[B(up)].matrix = Matrix.Translation(s) @ swing @ Matrix.Translation(-s) @ pb[B(up)].matrix
    bpy.context.view_layer.update()

for spec in specs:
    side, rng = spec.split(":")
    a, b = map(int, rng.split("-"))
    up, fore, hand, _ = ARMS[side]
    frames = list(range(max(a - EASE - 6, sc.frame_start), min(b + EASE + 6, sc.frame_end) + 1))
    # Two passes: bending the arm also turns the hand a little, so measure again.
    for attempt in range(2):
        limit = []
        for f in frames:
            sc.frame_set(f)
            limit.append(push_limit(up, hand))
        inside = [l for f, l in zip(frames, limit) if a <= f <= b and math.isfinite(l)]
        if not inside:
            raise SystemExit(f"{spec}: no body surface behind the hand in this range")
        reach = sorted(inside)[len(inside) // 2]
        want = []
        for f, l in zip(frames, limit):
            w = smooth01((f - (a - EASE)) / EASE) * smooth01(((b + EASE) - f) / EASE)
            near = min(l, 0.30) if a <= f <= b and math.isfinite(l) else reach
            want.append(w * near)
        shift = solve(want, limit)
        for f, x in zip(frames, shift):
            sc.frame_set(f)
            if abs(x) < 1e-5:
                continue
            move_hand(up, fore, hand, x)
            for i in (up, fore):
                p = pb[B(i)]
                p.keyframe_insert("rotation_quaternion" if p.rotation_mode == "QUATERNION" else "rotation_euler", frame=f)
        print(f"CONTACT {spec} pass {attempt + 1}: median move {reach*100:.1f} cm")

sc.frame_set(sc.frame_start)
bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB")
print("CONTACT wrote", dst)
