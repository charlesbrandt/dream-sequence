"""Refinement: stand a captured dance up on a level floor.

A phone tilted down makes the body lean and makes its height change as it moves
toward or away from the camera. This fits a plane to the lowest foot point over
the clip (its slope is the camera pitch), rotates the motion level, then removes
the height drift that is left.

    blender --background --factory-startup --python-exit-code 1 --python $S/floor.py -- in.glb out.glb

Assumes a flat floor, the camera looking along +Y, and that a foot is down on
every frame: it will pull a jump back to the ground. Run after contact.py.
"""
import bpy, math, sys
import numpy as np
from mathutils import Matrix
src, dst = sys.argv[-2], sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=src)
arm = next(o for o in sc.objects if o.type == "ARMATURE")
body = max((o for o in sc.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
acts = bpy.data.actions
f0 = int(min(a.frame_range[0] for a in acts)); f1 = int(max(a.frame_range[1] for a in acts))
sc.frame_start, sc.frame_end = f0, f1
feet = set()
for r in ("bone_004", "bone_020"):
    feet |= {c.name for c in arm.data.bones[r].children_recursive} | {r}
gi = {g.index for g in body.vertex_groups if g.name in feet}
fv = [v.index for v in body.data.vertices if sum(g.weight for g in v.groups if g.group in gi) > .5]
dg = bpy.context.evaluated_depsgraph_get()
W = arm.matrix_world
root = arm.pose.bones["bone_000"]
frames = list(range(f0, f1 + 1))
low, lean = [], []
def up_angle():
    v = (W @ arm.pose.bones["bone_037"].head) - (W @ arm.pose.bones["bone_001"].head)
    return math.degrees(math.atan2(v.y, v.z))
orig = []
for f in frames:
    sc.frame_set(f)
    e = body.evaluated_get(dg); m = e.to_mesh()
    low.append([tuple(e.matrix_world @ m.vertices[i].co) for i in fv]); e.to_mesh_clear()
    lean.append(up_angle()); orig.append(root.matrix.copy())
low = np.array(low)
def lowest(t):  # per-frame height of the lowest foot point, levelled by pitch t
    return (-math.sin(t) * low[:, :, 1] + math.cos(t) * low[:, :, 2]).min(axis=1)
def unevenness(t):
    z = lowest(t); return np.percentile(z, 85) - np.percentile(z, 15)
pitch = min(np.radians(np.arange(-45, 45.01, .25)), key=unevenness)
def spread(z): return (np.percentile(z, 95) - np.percentile(z, 5)) * 100
print(f"FLOOR fitted camera pitch {math.degrees(pitch):.1f} deg")
print(f"FLOOR foot height spread: raw {spread(lowest(0)):.1f} cm, after levelling {spread(lowest(pitch)):.1f} cm")
def smooth(x, sigma=4):
    n = int(3 * sigma); g = np.exp(-.5 * (np.arange(-n, n + 1) / sigma) ** 2)
    med = np.array([np.median(x[max(i-3, 0):i+4]) for i in range(len(x))])
    return np.convolve(np.pad(med, n, mode="edge"), g / g.sum(), mode="valid")
R = Matrix.Rotation(-pitch, 4, "X")
level = lowest(pitch)
dz = -smooth(level)

for i, f in enumerate(frames):
    sc.frame_set(f)
    W = arm.matrix_world.copy()  # the armature object is animated too
    root.matrix = W.inverted() @ Matrix.Translation((0, 0, dz[i])) @ R @ W @ orig[i]
    root.keyframe_insert("location", frame=f)
    root.keyframe_insert("rotation_quaternion" if root.rotation_mode == "QUATERNION" else "rotation_euler", frame=f)
after, lean2 = [], []
for f in frames:
    sc.frame_set(f)
    e = body.evaluated_get(dg); m = e.to_mesh()
    after.append(min((e.matrix_world @ m.vertices[i].co).z for i in fv)); e.to_mesh_clear()
    lean2.append(up_angle())
print(f"FLOOR foot height spread: final {spread(np.array(after)):.1f} cm, worst {max(map(abs, after))*100:.1f} cm from the floor")
print(f"FLOOR median torso lean: before {np.median(lean):.1f} deg, after {np.median(lean2):.1f} deg")
sc.frame_set(f0)
bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB")
print("FLOOR wrote", dst)
