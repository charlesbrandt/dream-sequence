"""Builds the film's shapes in Blender: ``*.shapes`` in, one ``.glb`` each out.

    blender --background --factory-startup --python-exit-code 1 \
        --python assets/build_shapes.py -- OUT_DIR assets/a.shapes [assets/b.shapes ...]

A ``.shapes`` file is Python, one definition per line, written as a pipeline of
operations on a primitive::

    cushion = box(0.72, 0.58, 0.15) | bevel(all, 0.05, segs=3) | align_z0(0) | mat("p0", color=(0.93,0.88,0.76)) | smooth(70)

Names starting with ``_`` are helpers (for ``cut`` and ``add``); every other
name becomes one part in the file's GLB. Lengths are metres, Z up; the exporter
turns that into glTF's Y up, which ``lib.py`` turns back.

Primitives: box, sphere, cyl, cone, torus, pipe, revolve, extrude2d, loft, sheet.
Operations: bevel, smooth, flat, mat, move, rot, align_z0, add, cut, array.
Only what the film uses is here; add to it when a shape needs more.

``mat("p3", ...)`` names a surface pattern, ``p`` and a number, which the
renderer reads; the colour is sRGB and is stored linear, as glTF wants.
Runs inside Blender, so it can import ``bpy``; nothing else here can.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

axis_names = {"x": "x", "y": "y", "z": "z"}


def _srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


class Shape:
    def __init__(self, bm):
        self.bm = bm
        self.mat = ("p0", (0.8, 0.8, 0.8))
        self.smooth = None

    def __or__(self, op):
        return op(self)

    def bounds(self):
        co = [v.co for v in self.bm.verts]
        lo = Vector((min(c[i] for c in co) for i in range(3)))
        hi = Vector((max(c[i] for c in co) for i in range(3)))
        return lo, hi

    def translate(self, v):
        bmesh.ops.translate(self.bm, verts=self.bm.verts, vec=Vector(v))
        return self

    def copy(self):
        s = Shape(self.bm.copy())
        s.mat, s.smooth = self.mat, self.smooth
        return s


def _finish(bm, at=None, z0=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    s = Shape(bm)
    if z0 is not None:
        s.translate((0, 0, z0 - s.bounds()[0].z))
    if at is not None:
        s.translate(at)
    return s


def _scaled(bm, sx, sy, sz):
    bmesh.ops.scale(bm, verts=bm.verts, vec=Vector((sx, sy, sz)))
    return bm


def _to_axis(bm, axis):
    """Turn a Z-axis solid so its axis runs along *axis*."""
    if axis == "y":
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"))
    elif axis == "x":
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"))


# ---------------------------------------------------------------- primitives
def box(sx, sy, sz, at=None, z0=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    return _finish(_scaled(bm, sx, sy, sz), at, z0)


def sphere(r, segs=32, at=None, z0=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=max(segs // 2, 6), radius=r)
    return _finish(bm, at, z0)


def cyl(r, h, segs=32, axis="z", at=None, z0=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r, radius2=r, depth=h)
    _to_axis(bm, axis)
    return _finish(bm, at, z0)


def cone(r0, r1, h, segs=32, at=None, z0=None):
    """Frustum, radius r0 at the bottom and r1 at the top; r1=0 is a point."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r0, radius2=r1, depth=h)
    return _finish(bm, at, z0)


def pipe(ro, ri, h, segs=32):
    return cyl(ro, h, segs=segs) | cut(cyl(ri, h * 2, segs=segs))


def _grid(bm, rings, closed_u):
    """Quads between consecutive rings (lists of equal-length vertex lists)."""
    for a, b in zip(rings, rings[1:]):
        n = len(a)
        for i in range(n if closed_u else n - 1):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))


def torus(R, r, segs=32, tube=12, at=None):
    bm = bmesh.new()
    rings = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        c, s = math.cos(a), math.sin(a)
        ring = []
        for j in range(tube):
            b = 2 * math.pi * j / tube
            rho = R + r * math.cos(b)
            ring.append(bm.verts.new((rho * c, rho * s, r * math.sin(b))))
        rings.append(ring)
    rings.append(rings[0])
    _grid(bm, rings, True)
    return _finish(bm, at)


def revolve(profile, segs=32, at=None):
    """Lathe a (radius, z) profile around Z; the ends close to the axis."""
    pts = [tuple(p) for p in profile]
    if pts[0][0] > 1e-9:
        pts.insert(0, (0.0, pts[0][1]))
    if pts[-1][0] > 1e-9:
        pts.append((0.0, pts[-1][1]))
    bm = bmesh.new()
    rings = []
    for r, z in pts:
        if r < 1e-9:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / segs),
                                        r * math.sin(2 * math.pi * k / segs), z)) for k in range(segs)])
    for a, b in zip(rings, rings[1:]):
        for k in range(segs):
            k2 = (k + 1) % segs
            if len(a) == 1:
                bm.faces.new((a[0], b[k2], b[k]))
            elif len(b) == 1:
                bm.faces.new((a[k], a[k2], b[0]))
            else:
                bm.faces.new((a[k], a[k2], b[k2], b[k]))
    return _finish(bm, at)


def _cap(bm, ring, triangulate=True):
    face = bm.faces.new(ring)
    if triangulate:
        bmesh.ops.triangulate(bm, faces=[face], quad_method="BEAUTY", ngon_method="EAR_CLIP")


def extrude2d(points, z0, z1):
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, z0)) for x, y in points]
    hi = [bm.verts.new((x, y, z1)) for x, y in points]
    n = len(points)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    _cap(bm, lo)
    _cap(bm, hi)
    return _finish(bm)


def loft(sections):
    """A solid through cross-sections, each ``(z, [(x, y), ...])``, all the same length."""
    bm = bmesh.new()
    rings = [[bm.verts.new((x, y, z)) for x, y in poly] for z, poly in sections]
    if len({len(r) for r in rings}) != 1:
        raise ValueError("loft sections must have the same number of points")
    _grid(bm, rings, True)
    _cap(bm, rings[0])
    _cap(bm, rings[-1])
    return _finish(bm)


def sheet(rows, t=0.01):
    """A grid of (x, y, z) points, given thickness t downward: a height field with a body."""
    bm = bmesh.new()
    top = [[bm.verts.new(p) for p in row] for row in rows]
    low = [[bm.verts.new((p[0], p[1], p[2] - t)) for p in row] for row in rows]
    for g in (top, low):
        for a, b in zip(g, g[1:]):
            for i in range(len(a) - 1):
                bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
    ni, nj = len(rows[0]), len(rows)
    for i in range(ni - 1):
        bm.faces.new((top[0][i], top[0][i + 1], low[0][i + 1], low[0][i]))
        bm.faces.new((top[-1][i + 1], top[-1][i], low[-1][i], low[-1][i + 1]))
    for j in range(nj - 1):
        bm.faces.new((top[j + 1][0], top[j][0], low[j][0], low[j + 1][0]))
        bm.faces.new((top[j][-1], top[j + 1][-1], low[j + 1][-1], low[j][-1]))
    return _finish(bm)


# ---------------------------------------------------------------- operations
def _op(fn):
    return fn


def bevel(edges, w, segs=1):
    def run(s):
        bmesh.ops.bevel(s.bm, geom=list(s.bm.edges), offset=w, segments=segs, affect="EDGES", profile=0.5)
        bmesh.ops.recalc_face_normals(s.bm, faces=s.bm.faces)
        return s
    return run


def smooth(angle=35):
    def run(s):
        s.smooth = angle
        return s
    return run


def flat():
    return smooth(None)


def mat(name, color=(0.8, 0.8, 0.8)):
    def run(s):
        s.mat = (name, tuple(color))
        return s
    return run


def move(x, y, z):
    return lambda s: s.translate((x, y, z))


def rot(rx, ry, rz):
    def run(s):
        m = Matrix.Rotation(math.radians(rz), 3, "Z") @ Matrix.Rotation(math.radians(ry), 3, "Y") \
            @ Matrix.Rotation(math.radians(rx), 3, "X")
        bmesh.ops.rotate(s.bm, verts=s.bm.verts, cent=(0, 0, 0), matrix=m)
        return s
    return run


def align_z0(z=0.0):
    return lambda s: s.translate((0, 0, z - s.bounds()[0].z))


def _places(at):
    if at is None:
        return [(0, 0, 0)]
    if isinstance(at[0], (int, float)):
        return [tuple(at)]
    return [tuple(a) for a in at]


def _boolean(s, other, operation):
    sc = bpy.context.scene.collection
    objs = []
    for bm, name in ((s.bm, "a"), (other.bm, "b")):
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        ob = bpy.data.objects.new(name, mesh)
        sc.objects.link(ob)
        objs.append(ob)
    mod = objs[0].modifiers.new("bool", "BOOLEAN")
    mod.object, mod.operation, mod.solver = objs[1], operation, "EXACT"
    bpy.context.view_layer.update()
    ev = objs[0].evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    s.bm.clear()
    s.bm.from_mesh(mesh)
    ev.to_mesh_clear()
    for ob in objs:
        mesh = ob.data
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(mesh)
    return s


def add(other, at=None):
    def run(s):
        for p in _places(at):
            _boolean(s, other.copy().translate(p), "UNION")
        return s
    return run


def cut(other, at=None):
    def run(s):
        for p in _places(at):
            _boolean(s, other.copy().translate(p), "DIFFERENCE")
        return s
    return run


def array(n, step):
    def run(s):
        base = s.bm.copy()
        for i in range(1, n):
            extra = base.copy()
            bmesh.ops.translate(extra, verts=extra.verts, vec=Vector(step) * i)
            mesh = bpy.data.meshes.new("t")
            extra.to_mesh(mesh)
            s.bm.from_mesh(mesh)
            bpy.data.meshes.remove(mesh)
            extra.free()
        base.free()
        return s
    return run


# ---------------------------------------------------------------- build
def build(src: Path, out: Path):
    ns = {k: v for k, v in globals().items() if not k.startswith("__")}
    ns.update(all="all", x="x", y="y", z="z")
    exec(compile(src.read_text(), str(src), "exec"), ns)
    parts = [(k, v) for k, v in ns.items() if isinstance(v, Shape) and not k.startswith("_")]

    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    materials = {}
    created = []
    for name, shape in parts:
        mesh = bpy.data.meshes.new(name)
        shape.bm.to_mesh(mesh)
        ob = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(ob)
        pattern, color = shape.mat
        key = (pattern, color)
        if key not in materials:
            m = bpy.data.materials.new(f"{pattern}__{len(materials)}")
            m.use_nodes = True
            m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = \
                (*[_srgb_to_linear(c) for c in color], 1.0)
            materials[key] = m
        mesh.materials.append(materials[key])
        created.append((ob, shape.smooth))
    bpy.context.view_layer.update()
    for ob, angle in created:
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        if angle is None:
            bpy.ops.object.shade_flat()
        else:
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle))
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=False,
                              export_yup=True, export_texcoords=False, export_normals=True,
                              export_materials="EXPORT", export_cameras=False, export_lights=False)
    print(f"{src.name}: {len(parts)} parts -> {out}")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    out_dir = Path(args[0])
    out_dir.mkdir(parents=True, exist_ok=True)
    for src in map(Path, args[1:]):
        build(src, out_dir / f"{src.stem}.glb")
