"""Render a captured GLB on a plain stage, from the front and from the side.

    blender --background --factory-startup --python-exit-code 1 --python $S/preview.py -- \
        in.glb outdir [--still]

Writes outdir/{front,side}/NNNN.png and prints measurements. Saves no .blend.
"""
import bpy, math, sys, os
from mathutils import Vector
args = sys.argv[sys.argv.index("--") + 1:]
glb, out, still = args[0], os.path.abspath(args[1]), "--still" in args
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=glb)
arm = next(o for o in sc.objects if o.type == "ARMATURE")
body = max((o for o in sc.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
for o in sc.objects:
    if o.type == "MESH" and o is not body:
        o.hide_render = True
act = arm.animation_data.action if arm.animation_data and arm.animation_data.action else None
acts = [act] if act else list(bpy.data.actions)
f0 = int(min(a.frame_range[0] for a in acts)); f1 = int(max(a.frame_range[1] for a in acts))
sc.frame_start, sc.frame_end = f0, f1
dg = bpy.context.evaluated_depsgraph_get()
lo, hi = Vector((1e9,)*3), Vector((-1e9,)*3)
lows = []
for f in range(f0, f1 + 1, 3):
    sc.frame_set(f)
    e = body.evaluated_get(dg); m = e.to_mesh()
    zmin = 1e9
    for v in (m.vertices[i] for i in range(0, len(m.vertices), 7)):
        p = e.matrix_world @ v.co
        zmin = min(zmin, p.z)
        for i in range(3):
            lo[i] = min(lo[i], p[i]); hi[i] = max(hi[i], p[i])
    lows.append(zmin); e.to_mesh_clear()
print(f"MEASURE bones={len(arm.data.bones)} verts={len(body.data.vertices)} frames={f0}-{f1}")
print(f"MEASURE extent_m x={hi.x-lo.x:.2f} y={hi.y-lo.y:.2f} z={hi.z-lo.z:.2f}")
s = sorted(lows)
print(f"MEASURE lowest_point_m p5={s[len(s)//20]:.3f} median={s[len(s)//2]:.3f} p95={s[-len(s)//20]:.3f}")
mat = bpy.data.materials.new("clay"); mat.diffuse_color = (.55, .58, .72, 1)
mat.use_nodes = True
mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.45, .5, .72, 1)
body.data.materials.clear(); body.data.materials.append(mat)
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, s[len(s)//2]))
g = bpy.data.materials.new("floor"); g.use_nodes = True
g.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.62, .6, .56, 1)
bpy.context.object.data.materials.append(g)
w = bpy.data.worlds.new("w"); w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (.75, .77, .8, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = .6
sc.world = w
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 3; sun.rotation_euler = (math.radians(40), 0, math.radians(35))
sc.collection.objects.link(sun)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam); sc.camera = cam
sc.render.engine = "CYCLES"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _gpu import use_best_device
use_best_device(sc)
sc.cycles.samples = 12; sc.cycles.use_denoising = True
sc.render.use_persistent_data = True
sc.render.resolution_x, sc.render.resolution_y = 540, 960
c = (lo + hi) / 2
dist = max(hi.z - lo.z, 2.0) * 1.9
for name, az in (("front", 0), ("side", 90)):
    a = math.radians(az)
    cam.location = c + Vector((math.sin(a) * dist, -math.cos(a) * dist, .25))
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    os.makedirs(f"{out}/{name}", exist_ok=True)
    frames = [f0 + 80] if still else range(f0, f1 + 1)
    for f in frames:
        sc.frame_set(f)
        sc.render.filepath = f"{out}/{name}/{f:04d}.png"
        bpy.ops.render.render(write_still=True)
