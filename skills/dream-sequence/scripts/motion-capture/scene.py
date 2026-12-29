"""Put every captured person on one level floor, keeping them where they were.

    blender --background --factory-startup --python-exit-code 1 --python $S/scene.py -- \
        capturedir outdir [--keep-height] [--pitch DEG] [--feet-only FILE.npz]

Reads capturedir/capture.json and slot-K.glb (from capture.py). A tilted camera is
removed by one rotation shared by everyone, so distances between people survive.
People are slid along the line of sight until they stand on the same floor, and
each person's leftover height drift is removed; --keep-height (for jumps and
stairs) does neither. While a person is off screen their pose is held.

Writes outdir/person-NN.scene.glb, numbered left to right as each first appears,
and outdir/scene.json. A short track (a false detection, usually) does not
count toward the tilt or the floor. --feet-only saves the foot points the tilt is
fitted on, for tilt.py, and stops. Assumes a flat floor and a camera that does not move.
"""
import bpy, json, math, os, sys
import numpy as np
from mathutils import Matrix

args = sys.argv[sys.argv.index("--") + 1:]
src, dst = os.path.abspath(args[0]), os.path.abspath(args[1])
keep_height = "--keep-height" in args
given_pitch = float(args[args.index("--pitch") + 1]) if "--pitch" in args else None
feet_only = args[args.index("--feet-only") + 1] if "--feet-only" in args else None
SOLID = 60  # frames a track needs to have a say in the shared floor
EDGE = 4  # frames; smoothing bleeds the empty slot's junk pose this far into a presence

info = json.load(open(os.path.join(src, "capture.json")))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 30
os.makedirs(dst, exist_ok=True)


def reliable(seen):
    seen = np.array(seen, bool)
    core = seen.copy()
    for i in np.flatnonzero(~seen):
        core[max(i - EDGE, 0):i + EDGE + 1] = False
    return core if core.sum() >= 5 else seen


people = []
for slot, seen in info["slots"].items():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(src, f"slot-{slot}.glb"))
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    body = max((o for o in new if o.type == "MESH"), key=lambda o: len(o.data.vertices))
    people.append(dict(slot=slot, arm=arm, body=body, seen=seen, objects=new))

N = len(next(iter(info["slots"].values())))
f0 = int(min(a.frame_range[0] for a in bpy.data.actions))
frames = list(range(f0, f0 + N))
sc.frame_start, sc.frame_end = frames[0], frames[-1]
dg = bpy.context.evaluated_depsgraph_get()

for p in people:
    arm, body = p["arm"], p["body"]
    feet = set()
    for r in ("bone_004", "bone_020"):
        feet |= {c.name for c in arm.data.bones[r].children_recursive} | {r}
    gi = {g.index for g in body.vertex_groups if g.name in feet}
    fv = [v.index for v in body.data.vertices if sum(g.weight for g in v.groups if g.group in gi) > .5]
    low, world, local = [], [], []
    for f in frames:
        sc.frame_set(f)
        e = body.evaluated_get(dg)
        m = e.to_mesh()
        low.append([tuple(e.matrix_world @ m.vertices[i].co) for i in fv])
        e.to_mesh_clear()
        world.append(arm.matrix_world @ arm.pose.bones["bone_000"].matrix)
        local.append({b.name: b.matrix_basis.copy() for b in arm.pose.bones if b.name != "bone_000"})
    core = reliable(p["seen"])
    good = np.flatnonzero(core)
    hold = np.array([good[np.abs(good - i).argmin()] for i in range(N)])
    p.update(low=np.array(low), world=world, local=local, core=core, hold=hold)

# Everyone is sampled; drop every imported action. Left in the file, the exporter
# attaches one to whichever armature has the same bone names, over our result.
for p in people:
    p["arm"].animation_data_clear()
for act in list(bpy.data.actions):
    bpy.data.actions.remove(act)

need = min(SOLID, N // 2)
solid = [p for p in people if sum(p["seen"]) >= need] or people
if feet_only:
    np.savez(feet_only, *[p["low"][p["core"]] for p in solid])
    sys.exit(0)
pooled = np.concatenate([p["low"][p["core"]] for p in solid])


def lowest(pts, t):  # per-frame height of the lowest foot point, levelled by pitch t
    return (-math.sin(t) * pts[:, :, 1] + math.cos(t) * pts[:, :, 2]).min(axis=1)


def spread(z):
    return np.percentile(z, 85) - np.percentile(z, 15)


def depth_range_of(pts):
    y = pts[:, :, 1].mean(axis=1)
    return float(np.percentile(y, 95) - np.percentile(y, 5))


def fit(groups):
    """The pitch that makes each group's feet most level, each at its own height."""
    return float(min(np.radians(np.arange(-30, 30.01, .25)),
                     key=lambda t: sum(len(g) * spread(lowest(g, t)) for g in groups)))


# One camera guesses a person's depth from their size, so two people can sit at
# wrong depths relative to each other, which looks like a tilted floor. Their own
# steps toward and away from the camera do not have that error: fit on those.
each = [p["low"][p["core"]] for p in solid]
depth_range = depth_range_of(pooled)
warnings = []
if given_pitch is not None:
    pitch = math.radians(given_pitch)
elif max(map(depth_range_of, each)) >= 0.25:
    pitch = fit(each)
elif depth_range >= 0.5:
    pitch = fit([pooled])
    warnings.append("nobody moves toward or away from the camera: tilt fitted from where people "
                    "stand, which is unreliable; pass --pitch if the body leans")
else:
    pitch = 0.0
    warnings.append(f"feet cover only {depth_range:.2f} m of depth: camera tilt not fitted, assumed level")
# Everyone stands on one floor. Someone placed too far down the line of sight
# (a body size guessed wrong) ends up under it, so slide each person along their
# rays from the camera until their feet reach the shared floor.
if not keep_height and len(people) > 1:
    ref = float(np.mean([np.median(lowest(g, pitch)) for g in each]))
    for p in people:
        z = float(np.median(lowest(p["low"][p["core"]], pitch)))
        s = ref / z if ref < -0.3 and z < -0.3 else 1.0  # needs a floor well below the camera
        if not 0.75 <= s <= 1.33:
            warnings.append(f"slot {p['slot']}: feet are far off the shared floor; depth left as captured")
            continue
        shift = (s - 1) * p["low"].mean(axis=1)  # per frame, along the ray to the feet
        p["low"] = p["low"] + shift[:, None, :]
        p["world"] = [Matrix.Translation(tuple(d)) @ w for d, w in zip(shift, p["world"])]
        p["depth_scale"] = s
    pooled = np.concatenate([p["low"][p["core"]] for p in solid])
floor = float(np.median(lowest(pooled, pitch)))
R = Matrix.Rotation(-pitch, 4, "X")
print(f"SCENE camera pitch {math.degrees(pitch):.1f} deg, floor {floor:.2f} m, depth range {depth_range:.2f} m")


def smooth(x, sigma=4):
    k = int(3 * sigma)
    g = np.exp(-.5 * (np.arange(-k, k + 1) / sigma) ** 2)
    med = np.array([np.median(x[max(i - 3, 0):i + 4]) for i in range(len(x))])
    return np.convolve(np.pad(med, k, mode="edge"), g / g.sum(), mode="valid")


def first_place(p):
    i = int(np.flatnonzero(p["core"])[0])
    return (R @ p["world"][i]).translation.x, i


people.sort(key=first_place)
report = []
for number, p in enumerate(people, 1):
    arm = p["arm"]
    level = lowest(p["low"], pitch)[p["hold"]]
    dz = np.full(N, -floor) if keep_height else -smooth(level)
    # drop the imported animation and parenting, then write world placement into the root bone
    arm.parent = None
    arm.matrix_world = Matrix.Identity(4)
    root = arm.pose.bones["bone_000"]
    track = []
    for i, f in enumerate(frames):
        j = p["hold"][i]
        sc.frame_set(f)
        for name, basis in p["local"][j].items():
            b = arm.pose.bones[name]
            b.matrix_basis = basis
            for path in ("location", "rotation_quaternion", "scale"):
                b.keyframe_insert(path, frame=f)
        placed = Matrix.Translation((0, 0, float(dz[i]))) @ R @ p["world"][j]
        root.matrix = placed
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_quaternion", frame=f)
        track.append(placed.translation.copy())
    name = f"person-{number:02d}"
    bpy.ops.object.select_all(action="DESELECT")
    for o in (arm, p["body"]):
        o.select_set(True)
    if p["body"].parent is not arm:
        p["body"].parent = arm
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(filepath=os.path.join(dst, f"{name}.scene.glb"),
                              export_format="GLB", use_selection=True,
                              export_animation_mode="ACTIVE_ACTIONS")
    ranges, start = [], None
    for i, v in enumerate(list(p["seen"]) + [0]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            ranges.append([start, i - 1])
            start = None
    steps = np.linalg.norm(np.diff(np.array(track), axis=0), axis=1)
    both = np.array(p["seen"][1:], bool) & np.array(p["seen"][:-1], bool)
    jumps = int((steps[both] > 0.4).sum())
    if jumps:
        warnings.append(f"{name}: {jumps} jumps of over 0.4 m in one frame; check for an identity swap")
    report.append({"name": name, "slot": int(p["slot"]), "present": ranges,
                   "depth_scale": round(p.get("depth_scale", 1.0), 3),
                   "start_position_m": [round(float(v), 3) for v in track[ranges[0][0]]]})
    print(f"SCENE {name}: present {ranges}")

for w in warnings:
    print("SCENE WARNING", w)
json.dump({"fps": 30, "frames": N, "camera_pitch_deg": round(math.degrees(pitch), 2),
           "people": report, "warnings": warnings},
          open(os.path.join(dst, "scene.json"), "w"), indent=1)
