"""The skinned James sitting: one still body, built like the walking one.

  blender --background --factory-startup --python blender/sit.py -- OUT_DIR

Writes OUT_DIR/james.blend (to look at) and OUT_DIR/frames.npz in the walk's
format, one frame, in the cat's own frame: facing +X, rump on z=0. It has no
skeleton. The head and tail are staged by cat_sitting in lib.py, which turns the
head and sways the tail. Running this again overwrites james.blend.
"""
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rig_james as rj  # noqa: E402


def fuse(bm, floor=None):
    """One smooth skin from overlapping shapes. floor: flatten whatever is below it."""
    mesh = bpy.data.meshes.new("james_skin")
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new("james_skin", mesh)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    mesh.remesh_voxel_size = rj.VOXEL
    bpy.ops.object.voxel_remesh()
    mod = ob.modifiers.new("soften", "SMOOTH")
    mod.iterations, mod.factor = 6, 0.6
    bpy.ops.object.modifier_apply(modifier="soften")
    if floor is not None:
        for v in ob.data.vertices:
            v.co.z = max(v.co.z, floor)
        ob.data.update()
    return ob


def build_skin():
    bm = bmesh.new()
    rj.ellipsoid(bm, (-0.070, 0, 0.085), (0.095, 0.085, 0.086))        # rump
    rj.capsule(bm, (-0.060, 0, 0.100), (0.030, 0, 0.210), 0.080, 0.064)  # back and belly
    rj.ellipsoid(bm, (0.042, 0, 0.195), (0.054, 0.058, 0.078))         # chest
    rj.capsule(bm, (0.032, 0, 0.235), (0.068, 0, 0.305), 0.052, 0.042)   # neck
    for _, s in rj.SIDES:
        rj.ellipsoid(bm, (-0.052, s * 0.068, 0.076), (0.086, 0.046, 0.072))  # haunch
        rj.capsule(bm, (-0.060, s * 0.090, 0.024), (0.028, s * 0.098, 0.019), 0.023, 0.019)
        rj.ellipsoid(bm, (0.028, s * 0.098, 0.019), (0.038, 0.027, 0.020))   # hind paw
        rj.ellipsoid(bm, (0.050, s * 0.040, 0.185), (0.032, 0.030, 0.050))   # shoulder
        rj.capsule(bm, (0.052, s * 0.038, 0.185), (0.082, s * 0.036, 0.030), 0.028, 0.021)
        rj.ellipsoid(bm, (0.092, s * 0.036, 0.019), (0.034, 0.028, 0.020))   # front paw
    return fuse(bm)


def paint(co):
    """Coat colour for each vertex: 0 orange, 1 dark, 2 cream."""
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    rng = np.random.default_rng(3)
    wob = np.sin(y * 60 + x * 40) * 0.5 + rng.normal(0, 0.05, len(x))
    kind = np.zeros(len(x), np.int8)
    up = 0.47 * x + 0.88 * z  # height along the leaning back
    kind[(np.sin(up * 105 + wob) > 0.45) & (x < 0.005) & (z > 0.045)] = 1
    legs = (x > 0.040) & (z < 0.155) & (np.abs(y) < 0.075)
    kind[legs & (np.sin(z * 150) > 0.55) & (z > 0.045)] = 1
    # a rounded bib, widest on the chest, ragged at the edge; it stops above the legs
    half = 0.050 * np.sqrt(np.clip(1 - ((z - 0.210) / 0.092) ** 2, 0, 1)) + 0.004 * np.sin(z * 260)
    bib = (x > 0.048) & (np.abs(y) < half) & ((z > 0.165) | (np.abs(y) < 0.017))
    kind[bib] = 2
    kind[(z < 0.036) & (x > -0.02)] = 2
    return kind


def still(build, coat):
    """Builds a pose with no skeleton and writes it as a one-frame motion."""
    rj.OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    skin = build()
    mesh = skin.data
    mesh.calc_loop_triangles()
    pos = np.array([v.co for v in mesh.vertices], np.float32)
    nrm = np.array([v.normal for v in mesh.vertices], np.float32)
    tris = np.array([t.vertices for t in mesh.loop_triangles], np.uint32)
    np.savez(rj.OUT / "frames.npz", pos=pos[None], nrm=nrm[None], tris=tris, kind=coat(pos),
             head=np.eye(4)[None], tips=np.zeros((1, 4, 3), np.float32), fps=rj.FPS)
    print(f"exported 1 frame, {len(pos)} vertices, {len(tris)} triangles")
    rj.paint = coat  # so the saved file gets this pose's coat
    rj.save(skin)


if __name__ == "__main__":
    still(build_skin, paint)
