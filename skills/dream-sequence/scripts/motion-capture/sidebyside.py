"""Put two BVH clips on two copies of the same MPFB body and render them side by side.

    blender --background --python-exit-code 1 --python $S/sidebyside.py -- \
        left.bvh mhr|cmu right.bvh mhr|cmu outdir [--stills 60,240,420]

Needs the MPFB extension, so no --factory-startup. Writes outdir/NNNN.png at 30 fps
for as long as the shorter clip lasts. Saves no .blend. Both sides get the same
treatment: no foot pinning, no cleanup, no fingers. Each dancer is turned to face
the camera on the first frame and scaled by leg length.
"""
import addon_utils, bpy, importlib, math, os, sys
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")))
from dreamkit import joints as joint_names
args = sys.argv[sys.argv.index("--") + 1:]
clips = [(os.path.abspath(args[0]), args[1]), (os.path.abspath(args[2]), args[3])]
out = os.path.abspath(args[4])
stills = [int(x) for x in args[args.index("--stills") + 1].split(",")] if "--stills" in args else None


# Both skeletons rest upright, but place their spine joints differently (MHR's pelvis segment rests 28 degrees
# further back than MPFB's, its upper chest 26 further forward). Pointing these bones where the source's point
# bends the body into a hump; they copy the source's turn from rest instead.
UPRIGHT = {"pelvis", "spine_01", "spine_02", "spine_03", "neck_01"}


def mhr_map():
    """Target bone -> (source joint, next target bone, source joint it points at). Names are the MHR file's."""
    j = lambda std: joint_names.native("mhr", std, "bvh")
    m = {"pelvis": (j("Hips"), "spine_01", j("Spine1")), "spine_01": (j("Spine1"), "spine_02", j("Spine2")),
         "spine_02": (j("Spine2"), "spine_03", j("Chest")), "spine_03": (j("Chest"), "neck_01", j("Neck1")),
         "neck_01": (j("Neck1"), "head", j("Head")), "head": (j("Head"), None, None)}
    for s, side in {"l": "Left", "r": "Right"}.items():
        cl, ua, la, ha, th, ca, fo = (j(side + part) for part in ("Shoulder", "Arm", "ForeArm", "Hand", "Leg", "Shin", "Foot"))
        m |= {f"clavicle_{s}": (cl, f"upperarm_{s}", ua), f"upperarm_{s}": (ua, f"lowerarm_{s}", la),
              f"lowerarm_{s}": (la, f"hand_{s}", ha), f"hand_{s}": (ha, None, None),
              f"thigh_{s}": (th, f"calf_{s}", ca), f"calf_{s}": (ca, f"foot_{s}", fo),
              f"foot_{s}": (fo, None, None)}
    return m


def cmu_map():
    """Target bone -> (source joint, next target bone, source joint it points at). Names are CMU's."""
    j = lambda std: joint_names.native("cmu", std)
    m = {"pelvis": (j("Hips"), "spine_02", j("Spine2")), "spine_01": (j("Spine1"), "spine_02", j("Spine2")),
         "spine_02": (j("Spine2"), "spine_03", j("Chest")), "spine_03": (j("Chest"), "neck_01", j("Neck2")),
         "neck_01": (j("Neck1"), "head", j("Head")), "head": (j("Head"), None, None)}
    for s, side in {"l": "Left", "r": "Right"}.items():
        m |= {f"clavicle_{s}": (j(side + "Shoulder"), f"upperarm_{s}", j(side + "Arm")),
              f"upperarm_{s}": (j(side + "Arm"), f"lowerarm_{s}", j(side + "ForeArm")),
              f"lowerarm_{s}": (j(side + "ForeArm"), f"hand_{s}", j(side + "Hand")), f"hand_{s}": (j(side + "Hand"), None, None),
              f"thigh_{s}": (j(side + "Leg"), f"calf_{s}", j(side + "Shin")),
              f"calf_{s}": (j(side + "Shin"), f"foot_{s}", j(side + "Foot")),
              f"foot_{s}": (j(side + "Foot"), None, None)}
    return m


bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable("bl_ext.blender_org.mpfb", default_set=True)
svc = "bl_ext.blender_org.mpfb.services."
H = importlib.import_module(svc + "humanservice").HumanService
T = importlib.import_module(svc + "targetservice").TargetService
sc = bpy.context.scene
sc.render.fps = 30
dg = bpy.context.evaluated_depsgraph_get()


def material(obj, rgb):
    m = bpy.data.materials.new("clay"); m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*rgb, 1)
    obj.data.materials.clear(); obj.data.materials.append(m)


def lowest(mesh):
    e = mesh.evaluated_get(dg); m = e.to_mesh()
    z = min((e.matrix_world @ v.co).z for v in m.vertices); e.to_mesh_clear()
    return z


def dancer(path, kind, x0, rgb):
    MAP = mhr_map() if kind == "mhr" else cmu_map()
    before = set(bpy.data.objects)
    axes = dict(axis_forward="Y", axis_up="Z") if kind == "mhr" else {}
    bpy.ops.import_anim.bvh(filepath=path, update_scene_fps=False, use_fps_scale=True,
                            update_scene_duration=False, **axes)
    S = next(o for o in set(bpy.data.objects) - before if o.type == "ARMATURE")
    a0, a1 = S.animation_data.action.frame_range
    f0, f1 = int(math.ceil(a0)) + (1 if kind == "cmu" else 0), int(a1)  # skip CMU's added T-pose
    head = lambda n: S.matrix_world @ S.pose.bones[n].head
    lhip, rhip = MAP["thigh_l"][0], MAP["thigh_r"][0]
    # Calibrate with the source's *rest* pose facing the way the MPFB rest pose does.
    # Doing it after the turn to camera twists the body by however far the first
    # frame has turned from rest (171 degrees on our dance: hips backwards).
    M0 = S.matrix_world.to_3x3().normalized()
    rl = M0 @ (S.data.bones[lhip].head_local - S.data.bones[rhip].head_local)
    SW = Matrix.Rotation(-math.atan2(rl.y, rl.x), 3, "Z") @ M0
    # CMU's head at zero rotation looks down. Its added T-pose frame is what "looking
    # straight ahead" is, so neck and head are calibrated from that instead.
    level = {}
    if kind == "cmu":
        sc.frame_set(int(a0))
        tl = head(lhip) - head(rhip)
        turn = Matrix.Rotation(-math.atan2(tl.y, tl.x), 3, "Z")
        level = {tb: turn @ (S.matrix_world @ S.pose.bones[MAP[tb][0]].matrix).to_3x3().normalized()
                 for tb in ("neck_01", "head")}
    sc.frame_set(f0)
    lat = head(lhip) - head(rhip)
    S.matrix_world = Matrix.Rotation(-math.atan2(lat.y, lat.x), 4, "Z") @ S.matrix_world
    bpy.context.view_layer.update()
    feet = [MAP["foot_l"][0], MAP["foot_r"][0]]
    feet += [c.name for n in feet for c in S.pose.bones[n].children_recursive]
    low, hips = [], []
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        low.append(min(head(n).z for n in feet)); hips.append(head(MAP["pelvis"][0]).copy())
    ground = float(np.percentile(low, 5))

    macro = T.get_default_macro_info_dict() | dict(gender=.15, age=.5, height=.6, weight=.5, muscle=.6)
    mesh = H.create_human(macro_detail_dict=macro)
    b2 = set(bpy.data.objects)
    H.add_builtin_rig(mesh, "game_engine")
    rig = next(o for o in set(bpy.data.objects) - b2 if o.type == "ARMATURE")
    material(mesh, rgb)
    d = rig.data.bones
    rest = lambda n: S.data.bones[n].head_local
    calf, foot = MAP["calf_l"][0], MAP["foot_l"][0]
    k = ((d["thigh_l"].head_local - d["calf_l"].head_local).length
         + (d["calf_l"].head_local - d["foot_l"].head_local).length) \
        / ((rest(lhip) - rest(calf)).length + (rest(calf) - rest(foot)).length)
    fix, aligned = {}, {}
    for tb, (sb, tc, sch) in MAP.items():
        align = Matrix.Identity(3)
        if tc and not (kind == "mhr" and tb in UPRIGHT):
            align = (d[tc].head_local - d[tb].head_local).rotation_difference(SW @ (rest(sch) - rest(sb))).to_matrix()
        elif tb.startswith("hand_"):
            align = aligned["lowerarm_" + tb[-1]]
        aligned[tb] = align
        fix[tb] = (SW @ S.data.bones[sb].matrix_local.to_3x3()).inverted() @ align @ d[tb].matrix_local.to_3x3()
    for tb, ref in level.items():
        fix[tb] = ref.inverted() @ d[tb].matrix_local.to_3x3()
    order = [b.name for b in d if b.name in MAP]
    for b in rig.pose.bones:
        b.rotation_mode = "QUATERNION"
    print(f"SIDE {os.path.basename(path)}: frames {f0}-{f1} ({(f1-f0+1)/30:.1f}s) scale {k:.4f} "
          f"height range {(max(h.z for h in hips)-min(h.z for h in hips))*k:.2f} m", flush=True)
    xy0 = Vector((np.median([h.x for h in hips]), np.median([h.y for h in hips])))
    return dict(S=S, rig=rig, mesh=mesh, MAP=MAP, fix=fix, order=order, k=k, f0=f0,
                n=f1 - f0 + 1, ground=ground, feet=feet, x0=x0, xy0=xy0)


def pose(c, i):
    sc.frame_set(c["f0"] + i)
    S, rig = c["S"], c["rig"]
    W = S.matrix_world.copy()
    hips = W @ S.pose.bones[c["MAP"]["pelvis"][0]].head
    floor = min((W @ S.pose.bones[n].head).z for n in c["feet"]) - c["ground"]
    rig.location = (0, 0, 0)
    for tb in c["order"]:
        p = rig.pose.bones[tb]
        R = (W @ S.pose.bones[c["MAP"][tb][0]].matrix).to_3x3().normalized() @ c["fix"][tb]
        bpy.context.view_layer.update()
        p.matrix = Matrix.Translation(p.head) @ R.to_4x4()
    bpy.context.view_layer.update()
    ph = rig.pose.bones["pelvis"].head
    xy = (Vector((hips.x, hips.y)) - c["xy0"]) * c["k"]
    rig.location = (xy.x + c["x0"] - ph.x, xy.y - ph.y, 0)
    bpy.context.view_layer.update()
    rig.location.z = max(floor, 0) * c["k"] - lowest(c["mesh"])


dancers = [dancer(*clips[0], -1.5, (.72, .48, .38)), dancer(*clips[1], 1.5, (.45, .5, .72))]
N = min(c["n"] for c in dancers)
xs = []
for i in range(N):
    for c in dancers:
        pose(c, i)
        c["rig"].keyframe_insert("location", frame=i + 1)
        for tb in c["order"]:
            c["rig"].pose.bones[tb].keyframe_insert("rotation_quaternion", frame=i + 1)
            if tb == "pelvis":
                c["rig"].pose.bones[tb].keyframe_insert("location", frame=i + 1)
        xs.append((c["rig"].matrix_world @ c["rig"].pose.bones["pelvis"].head)[:2])
    if i % 100 == 0:
        print("SIDE baked", i, flush=True)
def facing_error(c):
    """Degrees between the way the source's hips and chest face and the body's. Near 0 is right."""
    err = {"hips": [], "chest": []}
    for i in range(0, N, 5):
        sc.frame_set(c["f0"] + i)
        S, M = c["S"], {k: v[0] for k, v in c["MAP"].items()}
        src = {b: S.matrix_world @ S.pose.bones[M[b]].head for b in ("thigh_l", "thigh_r", "upperarm_l", "upperarm_r")}
        sc.frame_set(i + 1)
        tgt = {b: c["rig"].matrix_world @ c["rig"].pose.bones[b].head for b in src}
        for part, b in (("hips", "thigh"), ("chest", "upperarm")):
            a, z = src[b + "_l"] - src[b + "_r"], tgt[b + "_l"] - tgt[b + "_r"]
            err[part].append(abs(math.degrees(a.xy.angle_signed(z.xy, 0))))
    return ", ".join(f"{k} median {np.median(v):5.1f} worst {max(v):5.1f}" for k, v in err.items())


def gaze(c):
    """Degrees the face points above (+) or below (-) level."""
    el, b = [], c["rig"].data.bones["head"]
    for i in range(0, N, 2):
        sc.frame_set(i + 1)
        v = c["rig"].pose.bones["head"].matrix.to_3x3() @ b.matrix_local.to_3x3().inverted() @ Vector((0, -1, 0))
        el.append(math.degrees(math.asin(max(-1, min(1, v.normalized().z)))))
    return f"median {np.median(el):6.1f}  range {min(el):6.1f} to {max(el):6.1f}"


for c in dancers:
    print("SIDE gaze, degrees above level:", gaze(c), flush=True)
for c in dancers:
    print("SIDE facing error, degrees:", facing_error(c), flush=True)
for c in dancers:
    c["S"].hide_render = True
xs = np.array(xs)
lo, hi = xs.min(0), xs.max(0)
print("SIDE travel bounds", lo.round(2), hi.round(2))

bpy.ops.mesh.primitive_plane_add(size=80)
material(bpy.context.object, (.62, .6, .56))
w = bpy.data.worlds.new("w"); w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (.75, .77, .8, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = .6
sc.world = w
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 3; sun.rotation_euler = (math.radians(40), 0, math.radians(35))
sc.collection.objects.link(sun)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam); sc.camera = cam
half = (hi[0] - lo[0]) / 2 + .9
dist = max(half / .36, 6.5)
cam.location = ((lo[0] + hi[0]) / 2, lo[1] - dist, 1.45)
cam.rotation_euler = (math.radians(87.5), 0, 0)
sc.render.engine = "CYCLES"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _gpu import use_best_device
use_best_device(sc)
sc.cycles.samples = 12; sc.cycles.use_denoising = True
sc.render.use_persistent_data = True
sc.render.resolution_x, sc.render.resolution_y = 1280, 720
os.makedirs(out, exist_ok=True)
for f in stills or range(1, N + 1):
    sc.frame_set(f)
    sc.render.filepath = f"{out}/{f:04d}.png"
    bpy.ops.render.render(write_still=True)
print("SIDE done")
