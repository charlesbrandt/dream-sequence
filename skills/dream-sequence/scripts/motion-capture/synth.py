"""Render a test video of several people from open mocap, and write down the truth.

    blender --background --python-exit-code 1 --python $S/synth.py -- outdir \
        --clips a.bvh,b.bvh [--start S] [--seconds S] [--hide 2:1.0-2.0] [--blender-only-truth]

Each CMU BVH drives one clay MPFB body. Clips recorded together (CMU subjects
18/19, 20/21, 22/23, same take number) share a space, so the people keep their
real positions relative to each other. --hide N:a-b takes person N (from 1) off
screen from a to b seconds. Needs the MPFB extension (so no --factory-startup).
Writes outdir/frames/NNNN.png and outdir/truth.json.
"""
import addon_utils, bpy, importlib, json, math, os, sys
import numpy as np
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:]


def opt(name, default):
    return args[args.index(name) + 1] if name in args else default


out = os.path.abspath(args[0])
clips = [os.path.abspath(p) for p in opt("--clips", "").split(",")]
start, seconds = float(opt("--start", 0)), float(opt("--seconds", 4))
FOV, PITCH, CAM_Z = 42.0, 8.0, 1.5  # vertical degrees, degrees down, metres
W, H = 960, 540
YAW_OFF = 25.0  # degrees off side-on, so the scene has some depth
hide = {}
for i, a in enumerate(args):
    if a == "--hide":
        who, span = args[i + 1].split(":")
        hide[int(who) - 1] = [round(float(x) * 30) for x in span.split("-")]


def cmu_map():
    m = {"pelvis": ("Hips", "spine_02", "Spine"), "spine_01": ("LowerBack", "spine_02", "Spine"),
         "spine_02": ("Spine", "spine_03", "Spine1"), "spine_03": ("Spine1", "neck_01", "Neck1"),
         "neck_01": ("Neck", "head", "Head"), "head": ("Head", None, None)}
    for s, S in {"l": "Left", "r": "Right"}.items():
        m |= {f"clavicle_{s}": (S + "Shoulder", f"upperarm_{s}", S + "Arm"),
              f"upperarm_{s}": (S + "Arm", f"lowerarm_{s}", S + "ForeArm"),
              f"lowerarm_{s}": (S + "ForeArm", f"hand_{s}", S + "Hand"), f"hand_{s}": (S + "Hand", None, None),
              f"thigh_{s}": (S + "UpLeg", f"calf_{s}", S + "Leg"), f"calf_{s}": (S + "Leg", f"foot_{s}", S + "Foot"),
              f"foot_{s}": (S + "Foot", None, None)}
    return m


MAP = cmu_map()
# truth joint -> MPFB bone whose head is that joint
JOINTS = {"pelvis": "pelvis", "neck": "neck_01", "head": "head"}
for s in "lr":
    JOINTS |= {f"hip_{s}": f"thigh_{s}", f"knee_{s}": f"calf_{s}", f"ankle_{s}": f"foot_{s}",
               f"sho_{s}": f"upperarm_{s}", f"elb_{s}": f"lowerarm_{s}", f"wri_{s}": f"hand_{s}"}
COLOURS = [(.72, .48, .38), (.45, .5, .72), (.45, .62, .48), (.7, .65, .35)]

bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable("bl_ext.blender_org.mpfb", default_set=True)
svc = "bl_ext.blender_org.mpfb.services."
Human = importlib.import_module(svc + "humanservice").HumanService
Target = importlib.import_module(svc + "targetservice").TargetService
sc = bpy.context.scene
sc.render.fps = 30
dg = bpy.context.evaluated_depsgraph_get()


def material(obj, rgb):
    m = bpy.data.materials.new("clay")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*rgb, 1)
    obj.data.materials.clear()
    obj.data.materials.append(m)


def lowest(mesh):
    e = mesh.evaluated_get(dg)
    m = e.to_mesh()
    z = min((e.matrix_world @ v.co).z for v in m.vertices)
    e.to_mesh_clear()
    return z


def load(index, path):
    before = set(bpy.data.objects)
    bpy.ops.import_anim.bvh(filepath=path, update_scene_fps=False, use_fps_scale=True,
                            update_scene_duration=False)
    S = next(o for o in set(bpy.data.objects) - before if o.type == "ARMATURE")
    a0, a1 = S.animation_data.action.frame_range
    f0, f1 = int(math.ceil(a0)) + 1, int(a1)  # skip CMU's added T-pose
    head = lambda n: S.matrix_world @ S.pose.bones[n].head
    feet = [MAP["foot_l"][0], MAP["foot_r"][0]]
    feet += [c.name for n in feet for c in S.pose.bones[n].children_recursive]
    low, hips = [], []
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        low.append(min(head(n).z for n in feet))
        hips.append(head("Hips").copy())
    # calibrate with the source's rest pose facing the way MPFB's does
    M0 = S.matrix_world.to_3x3().normalized()
    rl = M0 @ (S.data.bones["LeftUpLeg"].head_local - S.data.bones["RightUpLeg"].head_local)
    SW = Matrix.Rotation(-math.atan2(rl.y, rl.x), 3, "Z") @ M0
    sc.frame_set(int(a0))  # CMU's head looks down at zero rotation; its T-pose is "straight ahead"
    tl = head("LeftUpLeg") - head("RightUpLeg")
    turn = Matrix.Rotation(-math.atan2(tl.y, tl.x), 3, "Z")
    level = {tb: turn @ (S.matrix_world @ S.pose.bones[MAP[tb][0]].matrix).to_3x3().normalized()
             for tb in ("neck_01", "head")}

    macro = Target.get_default_macro_info_dict() | dict(
        gender=.15, age=.5, height=.6 - .2 * (index % 2), weight=.5, muscle=.6)
    mesh = Human.create_human(macro_detail_dict=macro)
    b2 = set(bpy.data.objects)
    Human.add_builtin_rig(mesh, "game_engine")
    rig = next(o for o in set(bpy.data.objects) - b2 if o.type == "ARMATURE")
    material(mesh, COLOURS[index % len(COLOURS)])
    d = rig.data.bones
    rest = lambda n: S.data.bones[n].head_local
    k = ((d["thigh_l"].head_local - d["calf_l"].head_local).length
         + (d["calf_l"].head_local - d["foot_l"].head_local).length) \
        / ((rest("LeftUpLeg") - rest("LeftLeg")).length + (rest("LeftLeg") - rest("LeftFoot")).length)
    fix, aligned = {}, {}
    for tb, (sb, tc, sch) in MAP.items():
        align = Matrix.Identity(3)
        if tc:
            align = (d[tc].head_local - d[tb].head_local).rotation_difference(SW @ (rest(sch) - rest(sb))).to_matrix()
        elif tb.startswith("hand_"):
            align = aligned["lowerarm_" + tb[-1]]
        aligned[tb] = align
        fix[tb] = (SW @ S.data.bones[sb].matrix_local.to_3x3()).inverted() @ align @ d[tb].matrix_local.to_3x3()
    for tb, ref in level.items():
        fix[tb] = ref.inverted() @ d[tb].matrix_local.to_3x3()
    for b in rig.pose.bones:
        b.rotation_mode = "QUATERNION"
    S.hide_render = True
    return dict(S=S, rig=rig, mesh=mesh, fix=fix, order=[b.name for b in d if b.name in MAP], k=k,
                f0=f0, n=f1 - f0 + 1, ground=float(np.percentile(low, 5)), feet=feet, hips=hips)


people = [load(i, p) for i, p in enumerate(clips)]
first = round(start * 30)
N = min(min(p["n"] for p in people) - first, round(seconds * 30))
if N < 15:
    raise SystemExit("the clips are too short for that --start")
K = float(np.mean([p["k"] for p in people]))  # one scale for distances between people

xy = np.array([[(h.x, h.y) for h in p["hips"][first:first + N]] for p in people])
mean = xy.reshape(-1, 2).mean(0)
across = xy.mean(1)[-1] - xy.mean(1)[0]  # first person to last, side by side on screen
Q = Matrix.Rotation(-math.atan2(across[1], across[0]) + math.radians(YAW_OFF), 4, "Z")
for p in people:
    p["S"].matrix_world = Q @ p["S"].matrix_world
bpy.context.view_layer.update()
centre = Q @ Vector((mean[0], mean[1], 0))


def pose(p, i):
    sc.frame_set(p["f0"] + first + i)
    S, rig = p["S"], p["rig"]
    W_ = S.matrix_world.copy()
    hips = W_ @ S.pose.bones["Hips"].head
    floor = min((W_ @ S.pose.bones[n].head).z for n in p["feet"]) - p["ground"]
    rig.location = (0, 0, 0)
    for tb in p["order"]:
        b = rig.pose.bones[tb]
        R = (W_ @ S.pose.bones[MAP[tb][0]].matrix).to_3x3().normalized() @ p["fix"][tb]
        bpy.context.view_layer.update()
        b.matrix = Matrix.Translation(b.head) @ R.to_4x4()
    bpy.context.view_layer.update()
    ph = rig.pose.bones["pelvis"].head
    rig.location = ((hips.x - centre.x) * K - ph.x, (hips.y - centre.y) * K - ph.y, 0)
    bpy.context.view_layer.update()
    rig.location.z = max(floor, 0) * p["k"] - lowest(p["mesh"])


truth = [{k: [] for k in JOINTS} for _ in people]
present = [[] for _ in people]
for i in range(N):
    for n, p in enumerate(people):
        pose(p, i)
        rig = p["rig"]
        rig.keyframe_insert("location", frame=i + 1)
        for tb in p["order"]:
            rig.pose.bones[tb].keyframe_insert("rotation_quaternion", frame=i + 1)
            if tb == "pelvis":
                rig.pose.bones[tb].keyframe_insert("location", frame=i + 1)
        bpy.context.view_layer.update()
        for name, bone in JOINTS.items():
            truth[n][name].append(rig.matrix_world @ rig.pose.bones[bone].head)
        gone = n in hide and hide[n][0] <= i < hide[n][1]
        p["mesh"].hide_render = gone
        p["mesh"].keyframe_insert("hide_render", frame=i + 1)
        present[n].append(int(not gone))
    if i % 30 == 0:
        print("SYNTH posed", i, "of", N, flush=True)
for p in people:
    p["S"].animation_data_clear()

# camera: looks along +Y, pitched down, just far enough back that everyone stays in frame
pts = np.array([tuple(v) for t in truth for joint in t.values() for v in joint])
pts = np.concatenate([pts, pts + [0, 0, .25]])
pitch = math.radians(PITCH)
ty = math.tan(math.radians(FOV) / 2)
tx = ty * W / H
forward = np.array([0, math.cos(pitch), -math.sin(pitch)])
up = np.array([0, math.sin(pitch), math.cos(pitch)])
for dist in np.arange(3, 40, .25):
    eye = np.array([0, -dist, CAM_Z])
    rel = pts - eye
    z = rel @ forward
    if z.min() > 1 and (np.abs(rel[:, 0] / z) < .88 * tx).all() and (np.abs(rel @ up / z) < .9 * ty).all():
        break
else:
    raise SystemExit("could not frame everyone")
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.sensor_fit = "VERTICAL"
cam.data.angle = math.radians(FOV)
cam.location = tuple(eye)
cam.rotation_euler = (math.radians(90 - PITCH), 0, 0)

# truth is relative to the point on the floor under the camera, like the capture's output
os.makedirs(out, exist_ok=True)
json.dump({"fps": 30, "frames": N, "fov": FOV, "pitch": PITCH, "width": W, "height": H,
           "people": [{"clip": os.path.basename(c), "present": present[n],
                       "joints": {k: [[round(v.x, 4), round(v.y + float(dist), 4), round(v.z, 4)]
                                      for v in seq] for k, seq in truth[n].items()}}
                      for n, c in enumerate(clips)]},
          open(os.path.join(out, "truth.json"), "w"))

bpy.ops.mesh.primitive_plane_add(size=80)
material(bpy.context.object, (.62, .6, .56))
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (.75, .77, .8, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = .6
sc.world = world
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 3
sun.rotation_euler = (math.radians(40), 0, math.radians(35))
sc.collection.objects.link(sun)
sc.render.engine = "CYCLES"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _gpu import use_best_device  # noqa: E402

use_best_device(sc)
sc.cycles.samples = 12
sc.cycles.use_denoising = True
sc.render.use_persistent_data = True
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.frame_start, sc.frame_end = 1, N
sc.render.filepath = os.path.join(out, "frames") + "/"
bpy.ops.render.render(animation=True)
print("SYNTH done")
