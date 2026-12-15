"""Refinement: take uneven ground out from under a captured dance.

    blender --background --factory-startup --python-exit-code 1 --python $S/ground.py -- in.glb out.glb

On a sloping lawn one foot stands higher than the other. This fits a slope (plus
a constant left/right error in the capture) to the height difference between the
feet while both are still, removes it, and settles standing feet onto z=0. The
body is not rotated: people stand upright on a slope, so only the legs change.
The slope is separable from a short leg only if the dancer turns around.

Run after floor.py and before feet.py, which needs feet on the floor to find them.
"""
import bpy, math, sys
import numpy as np
from mathutils import Matrix, Vector
src, dst = sys.argv[-2], sys.argv[-1]
LEGS = {"left": (2, 3, 4, 8), "right": (18, 19, 20, 24)}  # thigh, shin, ankle, ball
SLOW, STANDING = 1.8, 0.035  # cm/frame; m above the fitted ground
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=src)
arm = next(o for o in sc.objects if o.type == "ARMATURE")
body = max((o for o in sc.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
pb = arm.pose.bones
B = lambda i: f"bone_{i:03d}"
acts = bpy.data.actions
f0 = int(min(a.frame_range[0] for a in acts)); f1 = int(max(a.frame_range[1] for a in acts))
sc.frame_start, sc.frame_end = f0, f1
frames = list(range(f0, f1 + 1)); N = len(frames)
fv = {}
for s, (_, _, an, _) in LEGS.items():
    names = {c.name for c in arm.data.bones[B(an)].children_recursive} | {B(an)}
    gi = {g.index for g in body.vertex_groups if g.name in names}
    fv[s] = [v.index for v in body.data.vertices if sum(g.weight for g in v.groups if g.group in gi) > .5]
dg = bpy.context.evaluated_depsgraph_get()

def sample():
    sole = {s: np.zeros(N) for s in LEGS}; ball = {s: np.zeros((N, 3)) for s in LEGS}
    for n, f in enumerate(frames):
        sc.frame_set(f)
        e = body.evaluated_get(dg); m = e.to_mesh()
        for s, (*_, b) in LEGS.items():
            sole[s][n] = min((e.matrix_world @ m.vertices[i].co).z for i in fv[s])
            ball[s][n] = arm.matrix_world @ pb[B(b)].head
        e.to_mesh_clear()
    return sole, ball

sole, ball = sample()
def slow(s):
    v = np.r_[0, np.linalg.norm(np.diff(ball[s][:, :2], axis=0), axis=1) * 100]
    return np.convolve(np.pad(v, 2, mode="edge"), np.ones(5) / 5, mode="valid") < SLOW
still = {s: slow(s) for s in LEGS}
def report(label, sole):
    for s in LEGS:
        h = sole[s][still[s]] * 100
        print(f"GROUND {label:6} {s:5}: standing height median {np.median(h):5.1f} cm | above 3cm {np.mean(h > 3):4.0%} | above 6cm {np.mean(h > 6):4.0%}")
report("before", sole)

both = still["left"] & still["right"]
dz = (sole["right"] - sole["left"])[both]
A = np.c_[(ball["right"] - ball["left"])[both][:, :2], np.ones(both.sum())]
w = np.ones(len(dz))
for _ in range(15):
    c = np.linalg.lstsq(A * np.sqrt(w)[:, None], dz * np.sqrt(w), rcond=None)[0]
    r = np.abs(dz - A @ c); w = np.minimum(1, .02 / np.maximum(r, 1e-6))
sx, sy, bias = c
grade = math.hypot(sx, sy)
print(f"GROUND fitted slope {math.degrees(math.atan(grade)):.1f} deg ({grade*100:.0f} cm per metre), right-foot capture error {bias*100:+.1f} cm")

def smooth(x, sigma):
    n = int(3 * sigma); g = np.exp(-.5 * (np.arange(-n, n + 1) / sigma) ** 2)
    return np.convolve(np.pad(x, n, mode="edge"), g / g.sum(), mode="valid")
under = {s: sx * ball[s][:, 0] + sy * ball[s][:, 1] + (bias if s == "right" else 0) for s in LEGS}
flat = {s: sole[s] - under[s] for s in LEGS}
common = -smooth(np.minimum(flat["left"], flat["right"]), 3)
move = {}
for s in LEGS:
    g = flat[s] + common
    on = still[s] & (g < STANDING)
    idx = np.where(on)[0]
    snap = np.interp(np.arange(N), idx, -g[idx]) if len(idx) else np.zeros(N)
    move[s] = smooth(-under[s] + common + snap, 1.5)

# The root drops as far as the lower foot needs; the other knee bends up the rest.
# Legs only ever shorten, so no knee is asked to straighten past its limit.
down = np.minimum(move["left"], move["right"])
def key(p, loc=False):
    p.keyframe_insert("rotation_quaternion" if p.rotation_mode == "QUATERNION" else "rotation_euler", frame=sc.frame_current)
    if loc: p.keyframe_insert("location", frame=sc.frame_current)
root = pb[B(0)]; keep = []
for f in frames:
    sc.frame_set(f); keep.append(root.matrix.copy())
for n, f in enumerate(frames):
    sc.frame_set(f)
    W = arm.matrix_world.copy()
    root.matrix = W.inverted() @ Matrix.Translation((0, 0, down[n])) @ W @ keep[n]
    key(root, loc=True)
    bpy.context.view_layer.update()
    for s, (th, sh, an, _b) in LEGS.items():
        up = move[s][n] - down[n]
        if up < 5e-4: continue
        Wi = W.inverted()
        h, k, a = (pb[B(i)].head.copy() for i in (th, sh, an))
        foot_rot = pb[B(an)].matrix.to_3x3().copy()
        goal = Wi @ (W @ a + Vector((0, 0, up)))
        l1, l2 = (k - h).length, (a - k).length
        dist = min(max((goal - h).length, abs(l1 - l2) + 1e-4), l1 + l2 - 1e-4)
        ang = lambda x: math.acos(min(max((l1*l1 + l2*l2 - x*x) / (2*l1*l2), -1), 1))
        axis = (k - h).cross(a - k)
        if axis.length > 1e-9:
            bend = Matrix.Rotation(ang((a - h).length) - ang(dist), 4, axis.normalized())
            pb[B(sh)].matrix = Matrix.Translation(k) @ bend @ Matrix.Translation(-k) @ pb[B(sh)].matrix
            bpy.context.view_layer.update()
        swing = (pb[B(an)].head - h).rotation_difference(goal - h).to_matrix().to_4x4()
        pb[B(th)].matrix = Matrix.Translation(h) @ swing @ Matrix.Translation(-h) @ pb[B(th)].matrix
        bpy.context.view_layer.update()
        pb[B(an)].matrix = Matrix.Translation(pb[B(an)].head) @ foot_rot.to_4x4()
        bpy.context.view_layer.update()
        for i in (th, sh, an): key(pb[B(i)])
after, _ = sample()
report("after", after)
print(f"GROUND deepest a foot goes below the floor: {min(after['left'].min(), after['right'].min())*100:.1f} cm")
sc.frame_set(f0)
bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB")
print("GROUND wrote", dst)
