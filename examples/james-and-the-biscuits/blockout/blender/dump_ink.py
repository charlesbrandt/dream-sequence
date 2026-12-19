"""Write the open .blend as inkrender's input: meshes.bin, scene and info.

  blender --background FILE.blend --python blender/dump_ink.py -- OUT_DIR

Read from the file, so editable in Blender: every mesh object's shape, position,
visibility and material colour; the camera; the sun, point lamps and world
colour. The ink_* custom properties hold what Blender has no setting for.
An object added by hand has none and is drawn plain, with its own outline.

Values are read from the evaluated scene, so anything animated is followed.
An object with ink_dents is read without its shape keys, which only show the
dents in Blender; the renderer makes them from the numbers. Nothing is saved.
"""
import hashlib
import struct
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

OUT = Path(sys.argv[sys.argv.index("--") + 1])
scene = bpy.context.scene
meshes, seen, cache = [], {}, {}


def srgb(c):
    return [v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in c[:3]]


def fmt(*values):
    return " ".join(f"{v:.5f}" for v in values)


def add(pos, nrm, idx):
    blob = struct.pack("<II", len(pos), len(idx)) + pos.tobytes() + nrm.tobytes() + idx.tobytes()
    key = hashlib.sha1(blob).digest()
    if key not in seen:
        seen[key] = len(meshes)
        meshes.append(blob)
    return seen[key]


def geometry(ob, dg):
    """[(mesh id, material slot)]: one entry for each material the object's faces use."""
    deforms = bool(ob.modifiers) or ob.data.shape_keys is not None
    if not deforms and ob.name in cache:
        return cache[ob.name]
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    loops = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get("loops", loops)
    slot = np.empty(nt, np.int32)
    me.loop_triangles.foreach_get("material_index", slot)
    vert = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", vert)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    normals = np.empty(len(me.loops) * 3, np.float32)
    me.corner_normals.foreach_get("vector", normals)
    co, normals = co.reshape(-1, 3), normals.reshape(-1, 3)
    parts = []
    for k in np.unique(slot):
        corner = loops.reshape(-1, 3)[slot == k].ravel()
        # a vertex is shared only where its faces agree on the normal, so hard edges stay hard
        rows = np.column_stack([vert[corner], np.round(normals[corner] * 1000).astype(np.int32)])
        _, first, inverse = np.unique(rows, axis=0, return_index=True, return_inverse=True)
        pick = corner[first]
        parts.append((add(co[vert[pick]].astype("<f4"), normals[pick].astype("<f4"),
                          inverse.reshape(-1, 3).astype("<u4")), int(k)))
    ev.to_mesh_clear()
    cache[ob.name] = parts
    return parts


cam = scene.camera
sun = next(o for o in scene.objects if o.type == "LIGHT" and o.data.type == "SUN")
lamps = [o for o in scene.objects if o.type == "LIGHT" and o.data.type == "POINT"]
drawn = sorted((o for o in scene.objects if o.type == "MESH"), key=lambda o: o.get("ink_order", 10 ** 9))
for ob in drawn:
    if "ink_dents" in ob:
        ob.shape_key_clear()
w, h = scene.render.resolution_x, scene.render.resolution_y
lines = [f"size {w} {h}"]
for frame in range(scene.frame_start, scene.frame_end + 1):
    scene.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    view, light = cam.evaluated_get(dg), sun.evaluated_get(dg)
    eye = view.matrix_world.translation
    ahead = eye + view.matrix_world.to_3x3() @ Vector((0, 0, -1))
    lines.append(f"cam {fmt(*eye, *ahead, np.degrees(view.data.angle))}")
    towards = light.matrix_world.to_3x3() @ Vector((0, 0, 1))
    lines.append(f"sun {fmt(*towards, *srgb(light.data.color))}")
    world = scene.world.evaluated_get(dg).node_tree.nodes["Background"].inputs["Color"].default_value
    lines.append(f"amb {fmt(*srgb(world))}")
    lines.append(f"shadow {fmt(*scene.evaluated_get(dg)['ink_shadow'])}")
    for o in lamps:
        ev = o.evaluated_get(dg)
        if not ev.hide_render:
            lines.append(f"lamp {fmt(*ev.matrix_world.translation, *srgb(ev.data.color), ev.data.energy / 30)}")
    for n, ob in enumerate(drawn):
        ev = ob.evaluated_get(dg)
        if ev.hide_render:
            continue
        m = fmt(*(v for row in ev.matrix_world[:3] for v in row))
        dents = list(ev.get("ink_dents", []))
        for mesh, k in geometry(ob, dg):
            mat = ob.material_slots[k].material if k < len(ob.material_slots) else None
            colour = list(mat.diffuse_color) if mat else [0.6, 0.6, 0.6, 1]
            c = srgb(colour)
            lines.extend(f"dent {fmt(*dents[j:j + 4])}" for j in range(0, len(dents), 4))
            lines.append(f"i {mesh} {ev.get('ink_group', 100000 + n)} {ev.get('ink_pattern', 0)} "
                         f"{c[0]:.3f} {c[1]:.3f} {c[2]:.3f} {colour[3]:.3f} {ev.get('ink_flags', 0)} {m}")
    lines.append("end")

with open(OUT / "meshes.bin", "wb") as f:
    f.write(struct.pack("<I", len(meshes)))
    f.writelines(meshes)
(OUT / "scene").write_text("\n".join(lines) + "\n")
(OUT / "info").write_text(f"{w} {h} {scene.frame_end - scene.frame_start + 1} {scene.render.fps}")
print(f"{len(meshes)} meshes")
