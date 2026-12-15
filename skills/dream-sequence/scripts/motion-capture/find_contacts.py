"""List moments where a hand may be touching the body, for a person to approve.

    blender --background --factory-startup --python-exit-code 1 --python $S/find_contacts.py -- in.glb

A candidate is a run of frames where most of the hand overlaps the torso as the
camera sees it and the hand moves little relative to the chest. A hand held in
front of the body without touching it looks the same from one camera, so check
each against the footage before passing it to contact.py. Run on the raw capture.
"""
import bpy, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree
src = sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=src)
arm = next(o for o in sc.objects if o.type == "ARMATURE")
body = max((o for o in sc.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
def weights_to(i, thr):
    root = f"bone_{i:03d}"
    names = {c.name for c in arm.data.bones[root].children_recursive} | {root}
    gi = {g.index for g in body.vertex_groups if g.name in names}
    return [sum(g.weight for g in v.groups if g.group in gi) > thr for v in body.data.vertices]
skip = [x or y for x, y in zip(weights_to(75, .15), weights_to(39, .15))]
faces = [tuple(p.vertices) for p in body.data.polygons if not any(skip[i] for i in p.vertices)]
hands = {s: (h, [i for i, x in enumerate(weights_to(h, .5)) if x][::6]) for s, h in (("left", 78), ("right", 42))}
acts = bpy.data.actions
f0 = int(min(a.frame_range[0] for a in acts)); f1 = int(max(a.frame_range[1] for a in acts))
dg = bpy.context.evaluated_depsgraph_get()
over = {s: [] for s in hands}; pos = {s: [] for s in hands}
for f in range(f0, f1 + 1):
    sc.frame_set(f)
    e = body.evaluated_get(dg); m = e.to_mesh()
    co = [e.matrix_world @ v.co for v in m.vertices]; e.to_mesh_clear()
    t = BVHTree.FromPolygons(co, faces)
    chest = (arm.matrix_world @ arm.pose.bones["bone_037"].matrix).inverted()
    for s, (h, hv) in hands.items():
        hit = sum(t.ray_cast(co[i], Vector((0, 1, 0)), .40)[0] is not None for i in hv)
        over[s].append(hit / len(hv))
        pos[s].append(chest @ (arm.matrix_world @ arm.pose.bones[f"bone_{h:03d}"].head))
n = f1 - f0 + 1
found = 0
for s in hands:
    ok = []
    for i in range(n):
        lo, hi = max(i - 3, 0), min(i + 3, n - 1)
        speed = (pos[s][hi] - pos[s][lo]).length / (hi - lo) * 100  # cm/frame
        ok.append(over[s][i] > .6 and speed < 2.5)
    runs, i = [], 0
    while i < n:
        if ok[i]:
            j = i
            while j + 1 < n and ok[j + 1]: j += 1
            if runs and i - runs[-1][1] <= 6: runs[-1][1] = j
            else: runs.append([i, j])
            i = j + 1
        else: i += 1
    for a, b in runs:
        if b - a + 1 >= 10:
            found += 1
            print(f"CANDIDATE {s}:{a+f0}-{b+f0}  ({(a+f0)/30:.1f}s to {(b+f0)/30:.1f}s, overlap {sum(over[s][a:b+1])/(b-a+1):.0%})")
print(f"CANDIDATE total {found}")
