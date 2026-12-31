"""Run inside Blender by test_retarget_spine.py. Made-up skeletons with our captures' joint names and
spine angles go through every way of putting a capture on a body (mpfb_motion.apply_bvh, sidebyside.py,
retarget.py, synth.py); prints one SPINE line of JSON for each. A straight frame is the rest pose, a bent
one leans 20 degrees further forward from the third spine bone up."""
import bpy, json, math, os, sys
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from dreamkit import joints
SCRIPTS = os.path.join(ROOT, "skills/dream-sequence/scripts/motion-capture")
work = sys.argv[sys.argv.index("--") + 1]
CHAIN = ["pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head"]


def up(lean, length):
    """A segment `length` cm long leaning `lean` degrees forward. Z is up, the figure faces -Y."""
    return (0, -length * math.sin(math.radians(lean)), length * math.cos(math.radians(lean)))


def limb(side, sign):
    names = lambda *parts: [joints.native("mhr", side + p, "bvh") for p in parts]
    shoulder, arm, fore, hand = names("Shoulder", "Arm", "ForeArm", "Hand")
    thigh, shin, foot = names("Leg", "Shin", "Foot")
    fingers = []
    for k, finger in enumerate(joints.MHR_FINGERS):
        chain = [joints.mhr_native(i) for i in joints.mhr_chain(finger, side[0].lower())]
        node = []
        for i, name in reversed(list(enumerate(chain))):
            node = [(name, (sign * (4 if i == 0 else 3), (k - 2) * (2 if i == 0 else 0), 0), node)]
        fingers += node
    return ((shoulder, (sign * 3, 0, 5), [(arm, (sign * 14, 0, 0), [(fore, (sign * 28, 0, -2), [
        (hand, (sign * 25, 0, -2), fingers)])])]),
        (thigh, (sign * 9, 0, -2), [(shin, (0, -1, -42), [(foot, (0, 1, -41), [])])]))


arm_l, leg_l = limb("Left", 1)
arm_r, leg_r = limb("Right", -1)
n = lambda std: joints.native("mhr", std, "bvh")
tree = (n("Hips"), (0, 0, 93), [(n("Spine1"), up(-58, 6), [(n("Spine2"), up(6, 11), [(n("Chest"), up(-3, 12), [
    (n("Neck1"), up(25, 22), [(n("Head"), up(17, 9), [])]), arm_l, arm_r])])]), leg_l, leg_r])

lines, order = ["HIERARCHY"], []


def write(node, kind, depth):
    name, offset, children = node
    pad = " " * depth
    order.append(name)
    lines.extend([f"{pad}{kind} {name}", pad + "{", f"{pad} OFFSET %.4f %.4f %.4f" % offset,
                  f"{pad} CHANNELS 6 Xposition Yposition Zposition Xrotation Yrotation Zrotation"])
    for child in children:
        write(child, "JOINT", depth + 1)
    if not children:
        lines.extend([pad + " End Site", pad + " {", pad + "  OFFSET 0 0 3", pad + " }"])
    lines.append(pad + "}")


write(tree, "ROOT", 0)
offsets = {}


def walk(node):
    offsets[node[0]] = node[1]
    for child in node[2]:
        walk(child)


walk(tree)
rows = [" ".join("%.4f %.4f %.4f %.1f 0 0" % (*offsets[j], 20 if (j == n("Spine2") and bent) else 0)
                 for j in order) for bent in (False, True)]
bvh = os.path.join(work, "source.bvh")
open(bvh, "w").write("\n".join(lines + ["MOTION", "Frames: 2", "Frame Time: 0.033333", *rows]) + "\n")


def leans(rig, posed):
    at = lambda b: rig.pose.bones[b].head if posed else rig.data.bones[b].head_local
    pts = [at(b) for b in CHAIN]
    across = at("thigh_l") - at("thigh_r")
    forward = Vector((across.y, -across.x, 0)).normalized()  # MPFB at rest faces -Y
    return [math.degrees(math.atan2((b - a).dot(forward), b.z - a.z)) for a, b in zip(pts, pts[1:])]


def report(tool, rest, straight, bent):
    print("SPINE", json.dumps({"tool": tool, "rest": rest, "straight": straight, "bent": bent}), flush=True)


# sidebyside.py: everything before it builds its two dancers
path = os.path.join(SCRIPTS, "sidebyside.py")
ns = {"__file__": path, "__name__": "tested"}
sys.argv = ["x", "--", bvh, "mhr", bvh, "mhr", work]
exec(compile(open(path).read().split("\ndancers = [")[0], path, "exec"), ns)
c = ns["dancer"](bvh, "mhr", 0.0, (.5, .5, .5))
got = []
for i in (0, 1):
    ns["pose"](c, i)
    bpy.context.view_layer.update()
    got.append(leans(c["rig"], True))
report("sidebyside", leans(c["rig"], False), *got)

# retarget.py takes the captured GLB: the same skeleton under its bone_NNN names, with any mesh
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = 30  # as retarget.py reads it, or frame 2 lands part way into the bend
bpy.ops.import_anim.bvh(filepath=bvh, axis_forward="Y", axis_up="Z")
arm = bpy.context.object
for bone in arm.data.bones:
    if not bone.name.startswith("End"):
        try:
            bone.name = joints.mhr_native(joints.mhr_index(bone.name), "glb")
        except KeyError:
            pass
bpy.ops.mesh.primitive_cube_add(size=.1)
glb = os.path.join(work, "source.glb")
bpy.ops.export_scene.gltf(filepath=glb)
path = os.path.join(SCRIPTS, "retarget.py")
got = []
for frame in (1, 2):
    ns = {"__file__": path, "__name__": "tested"}
    sys.argv = ["x", "--", glb, work, "--still", str(frame)]
    exec(compile(open(path).read().split("\nbpy.ops.mesh.primitive_plane_add")[0], path, "exec"), ns)
    rig = ns["targets"][0][1]
    bpy.context.scene.frame_set(frame)
    got.append(leans(rig, True))
report("retarget", leans(rig, False), *got)

# The CMU side: the same idea with CMU's joint names, its zero-length LowerBack and Neck, and the T-pose
# frame it adds in front. synth.py needs at least 15 frames after that one.
def cmu_limb(side, sign):
    return ((side + "Shoulder", (sign * 3, 0, 5), [(side + "Arm", (sign * 14, 0, 0), [
        (side + "ForeArm", (sign * 28, 0, -2), [(side + "Hand", (sign * 25, 0, -2), [])])])]),
        (side + "UpLeg", (sign * 9, 0, -2), [(side + "Leg", (0, -1, -42), [(side + "Foot", (0, 1, -41), [])])]))


arm_l, leg_l = cmu_limb("Left", 1)
arm_r, leg_r = cmu_limb("Right", -1)
tree = ("Hips", (0, 0, 93), [("LowerBack", (0, 0, 0), [("Spine", up(-20, 6), [("Spine1", up(6, 11), [
    ("Neck", up(-3, 12), [("Neck1", (0, 0, 0), [("Head", up(25, 20), [])])]), arm_l, arm_r])])]), leg_l, leg_r])
lines, order, offsets = ["HIERARCHY"], [], {}
write(tree, "ROOT", 0)
walk(tree)
rows = [" ".join("%.4f %.4f %.4f %.1f 0 0" % (*offsets[j], 20 if (j == "Spine" and f > 10) else 0)
                 for j in order) for f in range(21)]
cmu = os.path.join(work, "cmu.bvh")
open(cmu, "w").write("\n".join(lines + ["MOTION", "Frames: 21", "Frame Time: 0.033333", *rows]) + "\n")


def both(rig, straight, bent):
    got = []
    for frame in (straight, bent):
        bpy.context.scene.frame_set(frame)
        got.append(leans(rig, True))
    return (leans(rig, False), *got)


# apply_bvh: the film and character tools
import addon_utils, importlib
bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable("bl_ext.blender_org.mpfb", default_set=True)
sys.path.insert(0, SCRIPTS)
import mpfb_motion
Human = importlib.import_module("bl_ext.blender_org.mpfb.services.humanservice").HumanService
bpy.context.scene.render.fps = 30
mesh = Human.create_human()
rig = Human.add_builtin_rig(mesh, "game_engine")
n, _ = mpfb_motion.apply_bvh(rig, cmu)
report("apply_bvh", *both(rig, 1, n))

# synth.py: everything before it builds its scenery
path = os.path.join(SCRIPTS, "synth.py")
ns = {"__file__": path, "__name__": "tested"}
sys.argv = ["x", "--", os.path.join(work, "synth"), "--clips", cmu]
exec(compile(open(path).read().split("\nbpy.ops.mesh.primitive_plane_add")[0], path, "exec"), ns)
report("synth", *both(ns["people"][0]["rig"], 1, ns["N"]))

# sidebyside.py on a CMU clip
path = os.path.join(SCRIPTS, "sidebyside.py")
ns = {"__file__": path, "__name__": "tested"}
sys.argv = ["x", "--", cmu, "cmu", cmu, "cmu", work]
exec(compile(open(path).read().split("\ndancers = [")[0], path, "exec"), ns)
c = ns["dancer"](cmu, "cmu", 0.0, (.5, .5, .5))
got = []
for i in (0, c["n"] - 1):
    ns["pose"](c, i)
    bpy.context.view_layer.update()
    got.append(leans(c["rig"], True))
report("sidebyside-cmu", leans(c["rig"], False), *got)
