"""Put a captured dance on other bodies, made with MPFB2, and render them side by side.

    blender --background --python-exit-code 1 --python $S/retarget.py -- in.glb outdir [--still N]

Needs the MPFB extension (extensions.blender.org). The captured MHR body is on
the left; BODIES below are the others. Writes outdir/NNNN.png. Saves no .blend.
If in.plants.json exists (written by feet.py), feet are pinned again for each
body over the same frames. Wrists and fingers come from fingers.py. Hand
contacts are not re-solved for the new proportions.
"""
import addon_utils, bpy, importlib, json, math, os, sys
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fingers import HandMap
from dreamkit import joints as joint_names
args = sys.argv[sys.argv.index("--") + 1:]
src, out = os.path.abspath(args[0]), os.path.abspath(args[1])
still = int(args[args.index("--still") + 1]) if "--still" in args else None
BODIES = [
    ("man", dict(gender=1.0, age=.55, height=.95, weight=.85, muscle=.7), (.72, .48, .38)),
    ("kid", dict(gender=.3, age=.17, height=.5, weight=.45, muscle=.5), (.45, .62, .48)),
]
bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable("bl_ext.blender_org.mpfb", default_set=True)
svc = "bl_ext.blender_org.mpfb.services."
H = importlib.import_module(svc + "humanservice").HumanService
T = importlib.import_module(svc + "targetservice").TargetService
sc = bpy.context.scene
sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=src)
S = next(o for o in sc.objects if o.type == "ARMATURE")
smesh = max((o for o in sc.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
for o in sc.objects:
    if o.type == "MESH" and o is not smesh:
        o.hide_render = True
acts = list(bpy.data.actions)
f0 = int(min(a.frame_range[0] for a in acts)); f1 = int(max(a.frame_range[1] for a in acts))
B = lambda std: joint_names.native("mhr", std, "glb")  # standard name -> the GLB's bone_NNN
# target bone: (source joint, target child for direction, source child for direction); names are SOMA's
MAP = {"pelvis": ("Hips", "spine_01", "Spine1"), "spine_01": ("Spine1", "spine_02", "Spine2"),
       "spine_02": ("Spine2", "spine_03", "Chest"), "spine_03": ("Chest", "neck_01", "Neck1"),
       "neck_01": ("Neck1", "head", "Head"), "head": ("Head", None, None)}
for s_, side in {"l": "Left", "r": "Right"}.items():
    cl, ua, la, ha, th, ca, fo = (side + part for part in ("Shoulder", "Arm", "ForeArm", "Hand", "Leg", "Shin", "Foot"))
    MAP |= {f"clavicle_{s_}": (cl, f"upperarm_{s_}", ua), f"upperarm_{s_}": (ua, f"lowerarm_{s_}", la),
            f"lowerarm_{s_}": (la, f"hand_{s_}", ha),
            f"thigh_{s_}": (th, f"calf_{s_}", ca), f"calf_{s_}": (ca, f"foot_{s_}", fo), f"foot_{s_}": (fo, None, None)}

# Both skeletons rest upright, but place their spine joints differently (MHR's pelvis segment rests 28 degrees
# further back than MPFB's, its upper chest 26 further forward). Pointing these bones where the source's point
# bends the body into a hump; they copy the source's turn from rest instead.
UPRIGHT = {"pelvis", "spine_01", "spine_02", "spine_03", "neck_01"}

def material(obj, rgb):
    m = bpy.data.materials.new("clay"); m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*rgb, 1)
    obj.data.materials.clear(); obj.data.materials.append(m)
material(smesh, (.45, .5, .72))
targets = []
for name, shape, rgb in BODIES:
    macro = T.get_default_macro_info_dict() | shape
    mesh = H.create_human(macro_detail_dict=macro)
    before = set(bpy.data.objects)
    H.add_builtin_rig(mesh, "game_engine")
    rig = next(o for o in set(bpy.data.objects) - before if o.type == "ARMATURE")
    material(mesh, rgb)
    targets.append((name, rig, mesh))

sc.frame_set(f0)
SW = S.matrix_world.to_3x3().normalized()
def shead(i): return S.data.bones[B(i)].head_local
src_leg = (shead("LeftLeg") - shead("LeftShin")).length + (shead("LeftShin") - shead("LeftFoot")).length
plan = []
for n, (name, rig, mesh) in enumerate(targets):
    d = rig.data.bones
    leg = (d["thigh_l"].head_local - d["calf_l"].head_local).length + (d["calf_l"].head_local - d["foot_l"].head_local).length
    fix = {}
    for tb, (si, tc, sch) in MAP.items():
        rest_s = SW @ S.data.bones[B(si)].matrix_local.to_3x3()
        align = Matrix.Identity(3)
        if tc and tb not in UPRIGHT:
            tdir = d[tc].head_local - d[tb].head_local
            sdir = SW @ (shead(sch) - shead(si))
            align = tdir.rotation_difference(sdir).to_matrix()
        fix[tb] = rest_s.inverted() @ align @ d[tb].matrix_local.to_3x3()
    order = [b.name for b in d if b.name in MAP]
    for b in rig.pose.bones:
        b.rotation_mode = "QUATERNION"
    plan.append((rig, mesh, leg / src_leg, fix, order, 1.6 * (n + 1), HandMap(S, rig)))

dg = bpy.context.evaluated_depsgraph_get()
def lowest(mesh):
    e = mesh.evaluated_get(dg); m = e.to_mesh()
    z = min((e.matrix_world @ v.co).z for v in m.vertices); e.to_mesh_clear()
    return z
for f in (range(f0, f1 + 1) if still is None else [still]):
    sc.frame_set(f)
    W = S.matrix_world.copy()
    hips = W @ S.pose.bones[B("Hips")].head
    floor = lowest(smesh)
    for rig, mesh, k, fix, order, x0, hands in plan:
        rig.location = (0, 0, 0)
        for tb in order:
            p = rig.pose.bones[tb]
            R = (W @ S.pose.bones[B(MAP[tb][0])].matrix).to_3x3().normalized() @ fix[tb]
            bpy.context.view_layer.update()
            p.matrix = Matrix.Translation(p.head) @ R.to_4x4()
        bpy.context.view_layer.update()
        hands.apply(f)
        ph = rig.pose.bones["pelvis"].head
        rig.location = (hips.x * k + x0 - ph.x, hips.y * k - ph.y, 0)
        bpy.context.view_layer.update()
        rig.location.z = floor * k - lowest(mesh)
        rig.keyframe_insert("location", frame=f)
        for tb in order:
            rig.pose.bones[tb].keyframe_insert("rotation_quaternion", frame=f)
            if tb == "pelvis":
                rig.pose.bones[tb].keyframe_insert("location", frame=f)
    if f % 100 == 0:
        print("RETARGET baked", f, flush=True)

def pin_feet(rig, plants):
    """Hold each planted ball-of-foot still, with two-bone IK on this body's legs."""
    frames = list(range(f0, f1 + 1)); N = len(frames)
    pb = rig.pose.bones
    def balls():
        out = {s_: np.zeros((N, 2)) for s_ in ("left", "right")}
        for n, f in enumerate(frames):
            sc.frame_set(f)
            for s_ in out:
                out[s_][n] = (rig.matrix_world @ pb[f"ball_{s_[0]}"].head)[:2]
        return out
    def wander(d):
        w = [np.linalg.norm(d[s_][a:b + 1] - np.median(d[s_][a:b + 1], 0), axis=1).max() * 100
             for s_, runs in plants.items() for a, b in runs]
        return f"median {np.median(w):.1f} cm, worst {max(w):.1f} cm"
    d = balls(); before = wander(d)
    for _ in range(3):
        off = {}
        for s_, runs in plants.items():
            o = np.zeros((N, 2))
            for a, b in runs:
                o[a:b + 1] = np.median(d[s_][a:b + 1], 0) - d[s_][a:b + 1]
            if runs:
                o[:runs[0][0]] = o[runs[0][0]]; o[runs[-1][1] + 1:] = o[runs[-1][1]]
                for (_, b), (a, _) in zip(runs, runs[1:]):
                    t = np.linspace(0, 1, a - b + 1)[1:-1, None]; t = t * t * (3 - 2 * t)
                    o[b + 1:a] = o[b] * (1 - t) + o[a] * t
            off[s_] = o
        for n, f in enumerate(frames):
            sc.frame_set(f)
            W = rig.matrix_world.copy()
            for s_ in off:
                th, sh, an = (pb[f"{x}_{s_[0]}"] for x in ("thigh", "calf", "foot"))
                h, k, w = th.head.copy(), sh.head.copy(), an.head.copy()
                foot_rot = an.matrix.to_3x3().copy()
                goal = W.inverted() @ (W @ w + Vector((*off[s_][n], 0)))
                l1, l2 = (k - h).length, (w - k).length
                far = max((w - h).length, .997 * (l1 + l2))
                dist = min(max((goal - h).length, abs(l1 - l2) + 1e-4), far)
                ang = lambda x: math.acos(min(max((l1*l1 + l2*l2 - x*x) / (2*l1*l2), -1), 1))
                axis = (k - h).cross(w - k)
                if axis.length > 1e-9:
                    bend = Matrix.Rotation(ang((w - h).length) - ang(dist), 4, axis.normalized())
                    sh.matrix = Matrix.Translation(k) @ bend @ Matrix.Translation(-k) @ sh.matrix
                    bpy.context.view_layer.update()
                swing = (an.head - h).rotation_difference(goal - h).to_matrix().to_4x4()
                th.matrix = Matrix.Translation(h) @ swing @ Matrix.Translation(-h) @ th.matrix
                bpy.context.view_layer.update()
                an.matrix = Matrix.Translation(an.head) @ foot_rot.to_4x4()
                bpy.context.view_layer.update()
                for b_ in (th, sh, an):
                    b_.keyframe_insert("rotation_quaternion", frame=f)
        d = balls()
    print(f"RETARGET {rig.name} foot wander: before {before} | after {wander(d)}", flush=True)

plants_file = os.path.splitext(src)[0] + ".plants.json"
if still is None and os.path.exists(plants_file):
    for _name, rig, _mesh in targets:
        pin_feet(rig, json.load(open(plants_file)))

bpy.ops.mesh.primitive_plane_add(size=80)
material(bpy.context.object, (.62, .6, .56))
w = bpy.data.worlds.new("w"); w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (.75, .77, .8, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = .6
sc.world = w
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 3; sun.rotation_euler = (math.radians(40), 0, math.radians(35))
sc.collection.objects.link(sun)
xs, ys = [], []
for f in range(f0, f1 + 1, 15):
    sc.frame_set(f); h = S.matrix_world @ S.pose.bones[B("Hips")].head
    xs.append(h.x); ys.append(h.y)
cx, cy = (min(xs) + max(xs)) / 2 + 1.6, (min(ys) + max(ys)) / 2
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam); sc.camera = cam
cam.location = (cx, cy - 8.2, 1.35)
cam.rotation_euler = (math.radians(87), 0, 0)
sc.render.engine = "CYCLES"
from _gpu import use_best_device
use_best_device(sc)
sc.cycles.samples = 12; sc.cycles.use_denoising = True
sc.render.use_persistent_data = True
sc.render.resolution_x, sc.render.resolution_y = 1280, 720
os.makedirs(out, exist_ok=True)
for f in (range(f0, f1 + 1) if still is None else [still]):
    sc.frame_set(f)
    sc.render.filepath = f"{out}/{f:04d}.png"
    bpy.ops.render.render(write_still=True)
print("RETARGET done")
