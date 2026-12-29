"""Refinement: stop planted feet from sliding.

    blender --background --factory-startup --python-exit-code 1 --python $S/feet.py -- in.glb out.glb
    ... --python $S/feet.py -- in.glb --measure plants.json     # measure only

A foot is planted while its sole is near the floor, the ball of the foot is slow,
and it is still near where it landed (small low steps are slow too). During a plant the ball is pinned (so a foot can still pivot on it). The
root takes the part of the correction both feet share, and two-bone IK on each
leg takes the rest, blended across the steps in between.

Fixing writes the plants it used to out.plants.json. Pass that file to --measure
to score any other GLB or BVH of the same clip on the same frames. Needs a level
floor at z=0, so run after floor.py. Joint names come from dreamkit/joints.py (MHR rig).
"""
import bpy, json, math, os, sys
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")))
from dreamkit import joints
a_ = sys.argv[sys.argv.index("--") + 1:]
src = a_[0]
measure = a_[a_.index("--measure") + 1] if "--measure" in a_ else None
dst = None if measure else a_[1]
LEGS = {side: tuple(joints.mhr_index(f"{side.capitalize()}{part}") for part in ("Leg", "Shin", "Foot", "ToeBase"))
        for side in ("left", "right")}  # thigh, shin, ankle, ball
DOWN, SLOW, FAST, MIN_LEN = 0.045, 1.8, 3.2, 6  # m; cm/frame to start, to stay; frames
TRAVEL = 0.10  # m from where it landed; further than this is a step
STEP = 6  # frames, at least, between two plants of the same foot
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = 30
is_bvh = src.lower().endswith(".bvh")
if is_bvh:
    bpy.ops.import_anim.bvh(filepath=src, global_scale=.01, axis_forward="Y", axis_up="Z")
else:
    bpy.ops.import_scene.gltf(filepath=src)
arm = next(o for o in sc.objects if o.type == "ARMATURE")
def B(i): return joints.mhr_native(i, "bvh" if is_bvh else "glb")
pb = arm.pose.bones
acts = bpy.data.actions
f0 = int(min(a.frame_range[0] for a in acts)); f1 = int(max(a.frame_range[1] for a in acts))
if is_bvh:
    f0, f1 = 1, int(acts[0].frame_range[1])
sc.frame_start, sc.frame_end = f0, f1
frames = list(range(f0, f1 + 1)); N = len(frames)
def head(i): return arm.matrix_world @ pb[B(i)].head

def sample():
    out = {s: {"ball": np.zeros((N, 3)), "knee": np.zeros((N, 3))} for s in LEGS}
    for n, f in enumerate(frames):
        sc.frame_set(f)
        hip = head(1)
        for s, (th, sh, an, ball) in LEGS.items():
            out[s]["ball"][n] = head(ball)
            out[s]["knee"][n] = head(sh) - hip
    return out

def detect(d):
    plants = {}
    for s in LEGS:
        p = d[s]["ball"]
        v = np.r_[0, np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1) * 100]
        v = np.convolve(np.pad(v, 2, mode="edge"), np.ones(5) / 5, mode="valid")
        low = p[:, 2] < np.percentile(p[:, 2], 10) + DOWN
        runs, start = [], None
        for n in range(N + 1):
            ok = n < N and low[n] and v[n] < (FAST if start is not None else SLOW)
            if ok and start is not None:
                landed = p[start:start + 4, :2].mean(0)
                ok = np.linalg.norm(p[n, :2] - landed) < TRAVEL
            if ok and start is None: start = n
            elif not ok and start is not None:
                if n - start >= MIN_LEN: runs.append([start, n - 1])
                start = None
        for r, q in zip(runs, runs[1:]):  # leave a step long enough not to be a snap
            short = STEP - (q[0] - r[1] - 1)
            if short > 0:
                r[1] -= short // 2; q[0] += short - short // 2
        plants[s] = [r for r in runs if r[1] - r[0] + 1 >= 3]
    return plants

def report(label, d, plants):
    drift, speed = [], []
    for s, runs in plants.items():
        for a, b in runs:
            xy = d[s]["ball"][a:b + 1, :2]
            drift.append(np.linalg.norm(xy - np.median(xy, 0), axis=1).max() * 100)
            speed += list(np.linalg.norm(np.diff(xy, axis=0), axis=1) * 100)
    jerk = np.concatenate([np.linalg.norm(np.diff(d[s]["knee"], n=2, axis=0), axis=1) * 100 for s in LEGS])
    n = sum(map(len, plants.values()))
    print(f"FEET {label}: {n} plants | wander from pin: median {np.median(drift):.1f} cm, worst {max(drift):.1f} cm"
          f" | slide speed: median {np.median(speed):.2f} cm/frame | knee jerk p95 {np.percentile(jerk, 95):.2f}, max {jerk.max():.2f}")

d = sample()
if measure:
    report(src.split("/")[-1], d, json.load(open(measure)))
    raise SystemExit
plants = detect(d)
for s, runs in plants.items():
    print(f"FEET {s} plants:", " ".join(f"{a+f0}-{b+f0}" for a, b in runs))
report("before", d, plants)
json.dump(plants, open(dst.rsplit(".", 1)[0] + ".plants.json", "w"))

def smooth(x, sigma):
    n = int(3 * sigma); g = np.exp(-.5 * (np.arange(-n, n + 1) / sigma) ** 2); g /= g.sum()
    pad = np.pad(x, ((n, n), (0, 0)), mode="edge")
    return np.stack([np.convolve(pad[:, k], g, mode="valid") for k in range(x.shape[1])], 1)

def offsets(d):
    """Per foot, the xy move that puts the ball on its pin; eased across each step."""
    off = {}
    for s, runs in plants.items():
        o = np.zeros((N, 2))
        for a, b in runs:
            xy = d[s]["ball"][a:b + 1, :2]
            o[a:b + 1] = np.median(xy, 0) - xy
        if runs:
            o[:runs[0][0]] = o[runs[0][0]]; o[runs[-1][1] + 1:] = o[runs[-1][1]]
            for (_, b), (a, _) in zip(runs, runs[1:]):
                t = np.linspace(0, 1, a - b + 1)[1:-1, None]; t = t * t * (3 - 2 * t)
                o[b + 1:a] = o[b] * (1 - t) + o[a] * t
        off[s] = o
    return off

def key(p, loc=False):
    p.keyframe_insert("rotation_quaternion" if p.rotation_mode == "QUATERNION" else "rotation_euler", frame=sc.frame_current)
    if loc: p.keyframe_insert("location", frame=sc.frame_current)

def move_ankle(th, sh, an, shift):
    W = arm.matrix_world.copy(); Wi = W.inverted()
    s, k, w = (pb[B(i)].head.copy() for i in (th, sh, an))
    foot_rot = pb[B(an)].matrix.to_3x3().copy()
    goal = Wi @ (W @ w + shift)
    l1, l2 = (k - s).length, (w - k).length
    far = max((w - s).length, .997 * (l1 + l2))  # never straighten past this: the knee would snap
    dist = min(max((goal - s).length, abs(l1 - l2) + 1e-4), far)
    ang = lambda x: math.acos(min(max((l1*l1 + l2*l2 - x*x) / (2*l1*l2), -1), 1))
    axis = (k - s).cross(w - k)
    if axis.length > 1e-9:
        bend = Matrix.Rotation(ang((w - s).length) - ang(dist), 4, axis.normalized())
        pb[B(sh)].matrix = Matrix.Translation(k) @ bend @ Matrix.Translation(-k) @ pb[B(sh)].matrix
        bpy.context.view_layer.update()
    swing = (pb[B(an)].head - s).rotation_difference(goal - s).to_matrix().to_4x4()
    pb[B(th)].matrix = Matrix.Translation(s) @ swing @ Matrix.Translation(-s) @ pb[B(th)].matrix
    bpy.context.view_layer.update()
    pb[B(an)].matrix = Matrix.Translation(pb[B(an)].head) @ foot_rot.to_4x4()  # keep the foot's own angle
    bpy.context.view_layer.update()
    for i in (th, sh, an): key(pb[B(i)])

# 1. the shared part, on the root
off = offsets(d)
w = {s: np.zeros(N) for s in LEGS}
for s, runs in plants.items():
    for a, b in runs: w[s][a:b + 1] = 1
tot = w["left"] + w["right"]
shared = (off["left"] + off["right"]) / 2
for s, o in (("left", "right"), ("right", "left")):
    only = (w[s] == 1) & (w[o] == 0); shared[only] = off[s][only]
shared = smooth(shared, 3)
root = pb[B(0)]; keep = []
for f in frames:
    sc.frame_set(f); keep.append(root.matrix.copy())
for n, f in enumerate(frames):
    sc.frame_set(f)
    W = arm.matrix_world.copy()
    root.matrix = W.inverted() @ Matrix.Translation((*shared[n], 0)) @ W @ keep[n]
    key(root, loc=True)
# 2. the rest, on each leg; repeated because the ball moves a little differently from the ankle
for _ in range(3):
    off = offsets(sample())
    for n, f in enumerate(frames):
        sc.frame_set(f)
        for s, (th, sh, an, _b) in LEGS.items():
            if np.linalg.norm(off[s][n]) > 5e-4:
                move_ankle(th, sh, an, Vector((*off[s][n], 0)))
report("after", sample(), plants)
sc.frame_set(f0)
bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB")
print("FEET wrote", dst)
