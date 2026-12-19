"""Build a reviewable .blend from the files export_blend.py writes.

  blender --background --factory-startup --python blender/import_shot.py -- SHOT_DIR RIG.blend OUT.blend

RIG.blend is only read for a shot with the rigged James. Overwrites OUT.blend.
"""
import json
import sys
from math import radians
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

WORK, RIG, OUT = (Path(a) for a in sys.argv[sys.argv.index("--") + 1:])
EMISSIVE, NOSHADOW = 1, 2


def linear(c):
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


def shade(mat, rgb, alpha=1.0, glow=False):
    """The same colour in solid view (diffuse_color) and in rendered view (nodes)."""
    mat.diffuse_color = (*rgb, alpha)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Alpha"].default_value = alpha
    if glow:
        bsdf.inputs["Emission Color"].default_value = (*rgb, 1)
        bsdf.inputs["Emission Strength"].default_value = 1.0


def collection(name):
    col = bpy.data.collections.get(name)
    if not col:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def keys(block, path, frames, values):
    """Keys a property on the given frames; values is one row per frame. Much faster than keyframe_insert."""
    values = np.asarray(values, float).reshape(len(frames), -1)
    anim = block.animation_data or block.animation_data_create()
    anim.action = anim.action or bpy.data.actions.new(block.name)
    for j in range(values.shape[1]):
        curve = anim.action.fcurve_ensure_for_datablock(block, path, index=j)
        curve.keyframe_points.add(len(frames))
        curve.keyframe_points.foreach_set("co", np.column_stack([frames, values[:, j]]).astype(np.float32).ravel())
        curve.keyframe_points.foreach_set("interpolation", np.ones(len(frames), np.int32))  # linear
        curve.update()


def keys_if_moving(block, path, frames, values):
    if any(v != values[0] for v in values):
        keys(block, path, frames, values)


def dent_keys(ob, frames, dents):
    """Shows the renderer's dents in Blender: one absolute shape key per frame, played by one curve.

    dump_ink.py drops these keys and hands the ink_dents numbers to the renderer instead.
    """
    forward = np.array(ob.matrix_world)
    inverse = np.array(ob.matrix_world.inverted())
    rest = np.array([v.co for v in ob.data.vertices])
    world = rest @ forward[:3, :3].T + forward[:3, 3]
    ob.shape_key_add(name="flat", from_mix=False)
    for i, dent in zip(frames, dents):
        pressed = world.copy()
        for x, y, depth, radius in np.reshape(dent, (-1, 4)):
            pressed[:, 2] -= depth * np.exp(-((pressed[:, 0] - x) ** 2 + (pressed[:, 1] - y) ** 2) / radius ** 2)
        key = ob.shape_key_add(name=f"f{i}", from_mix=False)
        key.data.foreach_set("co", (pressed @ inverse[:3, :3].T + inverse[:3, 3]).astype(np.float32).ravel())
    sk = ob.data.shape_keys
    sk.use_relative = False
    keys(sk, "eval_time", frames, [sk.key_blocks[k + 1].frame for k in range(len(frames))])


data = json.loads((WORK / "shot.json").read_text())
arrays = np.load(WORK / "parts.npz")
n = data["frames"]
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
scene = bpy.context.scene
scene.render.fps = data["fps"]
scene.frame_start, scene.frame_end = 0, n - 1
scene.render.resolution_x, scene.render.resolution_y = data["size"]
scene.view_settings.view_transform = "Standard"

# ---- the set and actors
meshes, materials = {}, {}
for o in data["objects"]:
    part, glow = o["part"], bool(o["flags"] & EMISSIVE)
    if part not in meshes:
        mesh = bpy.data.meshes.new(part)
        mesh.from_pydata(arrays[f"{part}:pos"].tolist(), [], arrays[f"{part}:idx"].tolist())
        mesh.normals_split_custom_set_from_vertices(arrays[f"{part}:nrm"].tolist())
        mesh.materials.append(None)  # each object brings its own colour
        meshes[part] = mesh
    key = (tuple(o["color"]), o["alpha"], glow)
    if key not in materials:
        materials[key] = bpy.data.materials.new("colour")
        shade(materials[key], linear(o["color"]), o["alpha"], glow)
    ob = bpy.data.objects.new(part, meshes[part].copy() if o["dents"] else meshes[part])
    collection(o["label"]).objects.link(ob)
    ob.material_slots[0].link = "OBJECT"
    ob.material_slots[0].material = materials[key]
    ob.visible_shadow = not o["flags"] & NOSHADOW
    there = [int(i) for i in o["frames"]]
    ob["ink_order"], ob["ink_flags"] = o["order"], o["flags"]
    for name, table in (("ink_group", o["groups"]), ("ink_pattern", o["patterns"])):
        values = [table[str(i)] for i in there]
        ob[name] = values[0]
        keys_if_moving(ob, f'["{name}"]', there, values)
    matrices = [o["frames"][str(i)] for i in there]
    frames = [Matrix([m[0:4], m[4:8], m[8:12], [0, 0, 0, 1]]) for m in matrices]
    ob.matrix_world = frames[0]
    if any(m != matrices[0] for m in matrices):
        ob.rotation_mode = "QUATERNION"
        loc, rot, scale, last = [], [], [], None
        for m in frames:
            at, turn, size = m.decompose()
            if last:
                turn.make_compatible(last)
            last = turn
            loc.append(tuple(at))
            rot.append(tuple(turn))
            scale.append(tuple(size))
        keys(ob, "location", there, loc)
        keys(ob, "rotation_quaternion", there, rot)
        keys(ob, "scale", there, scale)
    if len(there) < n:  # there only part of the time, such as closed eyes
        present, shown = set(there), None
        for i in range(n):
            if (i in present) != shown:
                shown = i in present
                ob.hide_viewport = ob.hide_render = not shown
                ob.keyframe_insert("hide_viewport", frame=i)
                ob.keyframe_insert("hide_render", frame=i)
    if o["dents"]:
        dents = [o["dents"][str(i)] for i in there]
        ob["ink_dents"] = dents[0]
        keys_if_moving(ob, '["ink_dents"]', there, dents)
        bpy.context.view_layer.update()
        dent_keys(ob, there, dents)

# ---- James: the rig as it is, moved to where the shot puts him
if data["james"]:
    with bpy.data.libraries.load(str(RIG)) as (src, dst):
        dst.objects = [name for name in src.objects if name != "Plane"]
    place = bpy.data.objects.new("james_place", None)
    rig_col = collection("james rig")
    rig_col.objects.link(place)
    place.matrix_world = Matrix(np.array(data["james"]).reshape(4, 4).tolist())
    for ob in dst.objects:
        rig_col.objects.link(ob)
        if ob.parent is None:
            ob.parent = place
        if ob.type == "MESH":
            for mat in ob.data.materials:
                shade(mat, tuple(mat.diffuse_color[:3]))

# ---- camera and lights
cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.sensor_fit = "HORIZONTAL"
every = list(range(n))
eyes, turns = [], []
for c in data["cameras"]:
    eye, target = Vector(c["eye"]), Vector(c["target"])
    eyes.append(tuple(eye))
    turns.append(tuple((target - eye).to_track_quat("-Z", "Y").to_euler()))
cam.location, cam.rotation_euler = eyes[0], turns[0]
keys(cam, "location", every, eyes)
keys(cam, "rotation_euler", every, turns)
for i, c in enumerate(data["cameras"]):
    cam.data.angle = radians(c["fov"])
    cam.data.keyframe_insert("lens", frame=i)

lit = data["lights"]  # one entry per frame; keyed only where it changes, as at a cut


def animated(block, path, values):
    setattr(block, path, values[0])
    keys_if_moving(block, path, every, values)


sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
scene.collection.objects.link(sun)
animated(sun, "rotation_euler", [tuple(Vector(f["sun_dir"]).to_track_quat("Z", "Y").to_euler()) for f in lit])
animated(sun.data, "color", [linear(f["sun"]) for f in lit])
sun.data.energy = 8.0
for k in range(len(lit[0]["lamps"])):
    lamp = bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", "POINT"))
    scene.collection.objects.link(lamp)
    animated(lamp, "location", [tuple(f["lamps"][k][0]) for f in lit])
    animated(lamp.data, "color", [linear(f["lamps"][k][1]) for f in lit])
    animated(lamp.data, "energy", [30 * f["lamps"][k][2] for f in lit])

scene.world = scene.world or bpy.data.worlds.new("world")
scene.world.use_nodes = True
back = scene.world.node_tree.nodes["Background"]
ambient = [(*linear(f["amb"]), 1) for f in lit]
back.inputs["Color"].default_value = ambient[0]
if any(c != ambient[0] for c in ambient):  # a socket is animated through its node tree
    keys(scene.world.node_tree, back.inputs["Color"].path_from_id("default_value"), every, ambient)
back.inputs["Strength"].default_value = 1.5

shadows = [[float(v) for v in f["shadow"]] for f in lit]
scene["ink_shadow"] = shadows[0]
keys_if_moving(scene, '["ink_shadow"]', every, shadows)

# ---- open looking through the camera, in solid view with the colours on
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.region_3d.view_perspective = "CAMERA"
            space.shading.type = "SOLID"
            space.shading.color_type = "MATERIAL"
            space.overlay.show_relationship_lines = False

scene.frame_set(0)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT))
print(f"wrote {OUT}: {len(data['objects'])} set and actor objects, {n} frames")
