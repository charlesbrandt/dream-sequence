"""Measure an arm: jitter of the wrist, and how deep the hand goes into the body.

    blender --background --factory-startup --python-exit-code 1 --python $S/measure.py -- \
        in.glb left 280-350 [-v]

jerk is the second difference of the wrist position relative to the chest, in
cm/frame^2. depth is how far the deepest hand vertex is inside the torso, in cm.
"""
import bpy, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a_ = sys.argv[sys.argv.index("--") + 1:]
src, side, rng = a_[:3]
a, b = map(int, rng.split("-"))
up, hand = {"left": (75, 78), "right": (39, 42)}[side]
B = lambda i: f"bone_{i:03d}"
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=src)
arm = next(o for o in sc.objects if o.type == "ARMATURE")
body = max((o for o in sc.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
def verts_of(root, thr):
    names = {c.name for c in arm.data.bones[root].children_recursive} | {root}
    gi = {g.index for g in body.vertex_groups if g.name in names}
    return [sum(g.weight for g in v.groups if g.group in gi) > thr for v in body.data.vertices]
isarm = verts_of(B(up), .15) 
other = verts_of(B({75: 39, 39: 75}[up]), .15)
hv = [i for i, x in enumerate(verts_of(B(hand), .5)) if x]
faces = [tuple(p.vertices) for p in body.data.polygons if not any(isarm[i] or other[i] for i in p.vertices)]
dg = bpy.context.evaluated_depsgraph_get()
pos, depth = {}, {}
for f in range(a, b + 1):
    sc.frame_set(f)
    chest = arm.matrix_world @ arm.pose.bones[B(37)].matrix
    pos[f] = chest.inverted() @ (arm.matrix_world @ arm.pose.bones[B(hand)].head)
    e = body.evaluated_get(dg); m = e.to_mesh()
    co = [e.matrix_world @ v.co for v in m.vertices]; e.to_mesh_clear()
    t = BVHTree.FromPolygons(co, faces)
    d = 0
    for i in hv[::3]:
        q, n, _, dist = t.find_nearest(co[i], 0.12)
        if q is not None and (co[i] - q).dot(n) < 0:
            d = max(d, dist)
    depth[f] = d * 100
jerk = {f: (pos[f+1] - 2*pos[f] + pos[f-1]).length * 100 for f in range(a+1, b)}
if "-v" in a_:
    for f in jerk: print(f"M {f} jerk {jerk[f]:6.2f} depth {depth[f]:5.1f}")
j = sorted(jerk.values())
bad = [f for f in depth if depth[f] > 1.5]
print(f"M {src.split('/')[-1]}: jerk median {j[len(j)//2]:.2f} p95 {j[int(len(j)*.95)]:.2f} max {j[-1]:.2f} | inside body >1.5cm on {len(bad)}/{len(depth)} frames, deepest {max(depth.values()):.1f} cm")
