"""Puts the walking James, the same skin, skeleton, weights and paint, into a held pose.

A pose is where the joints go. The rest skin is bent by the skeleton, then fused again into
one surface, which closes the folds a sharp bend leaves (a thigh pressed into the belly).
Coat colours are painted on the standing cat and carried over, so the markings are his.
Used by sitpose.py.
"""
from math import cos, radians, sin

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

import rig_james as rj
import sit


def along(a, length, degrees):
    """A point length from a, degrees above straight ahead, in the side plane."""
    return a + Vector((cos(radians(degrees)), 0, sin(radians(degrees)))) * length


def bend(a, b, l1, l2, toward):
    """The middle joint of a two-bone limb from a to b, bending toward `toward`."""
    d = b - a
    n = min(d.length, (l1 + l2) * 0.999)
    u = d.normalized()
    x = (l1 * l1 - l2 * l2 + n * n) / (2 * n)
    side = Vector(toward) - u * Vector(toward).dot(u)
    return a + u * x + side.normalized() * max(l1 * l1 - x * x, 0.0) ** 0.5


def place(rig, name, head, tail):
    """Points a bone from head to tail, rolling it as little as possible from rest.
    It stretches to reach, so compare the lengths print_stretch reports."""
    pb = rig.pose.bones[name]
    rest = pb.bone.matrix_local
    d0, d1 = pb.bone.tail_local - pb.bone.head_local, tail - head
    spin = d0.rotation_difference(d1).to_matrix()
    pb.matrix = Matrix.Translation(head) @ (spin @ rest.to_3x3()).to_4x4() @ Matrix.Scale(d1.length / d0.length, 4, (0, 1, 0))
    bpy.context.view_layer.update()


def carried(rig, name, point):
    """Where a rest-pose point goes when it rides on a posed bone."""
    pb = rig.pose.bones[name]
    return pb.matrix @ pb.bone.matrix_local.inverted() @ Vector(point)


def length(rig, name):
    return rig.data.bones[name].length


def rigged():
    """The walking cat without his tail, bound and ready to pose. The tail is staged per shot."""
    rj.TAIL = rj.TAIL[:1]
    skin = rj.build_skin()
    rig = rj.build_skeleton()
    rj.bind(skin, rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for b in rig.data.edit_bones:
        b.use_connect = False  # a connected bone ignores being moved
        b.inherit_scale = "NONE"
    bpy.ops.object.mode_set(mode="OBJECT")
    return skin, rig


def snapshot(skin):
    dg = bpy.context.evaluated_depsgraph_get()
    ob = skin.evaluated_get(dg)
    mesh = ob.to_mesh()
    mesh.calc_loop_triangles()
    out = (np.array([v.co for v in mesh.vertices]), np.array([v.normal for v in mesh.vertices]),
           np.array([t.vertices for t in mesh.loop_triangles]))
    ob.to_mesh_clear()
    return out


def fused(skin, extra, floor):
    """The bent skin and the extra shapes remeshed as one, coloured from the bent skin."""
    kind = rj.paint(np.array([v.co for v in skin.data.vertices], np.float32))
    pos, nrm, tris = snapshot(skin)
    tree = KDTree(len(pos))
    for i, p in enumerate(pos):
        tree.insert(p, i)
    tree.balance()
    bm = bmesh.new()
    verts = [bm.verts.new(p) for p in pos]
    for t in tris:
        bm.faces.new([verts[i] for i in t])
    extra(bm)
    bpy.data.objects.remove(skin)
    out = sit.fuse(bm, floor=floor)

    def coat(co):
        """For each vertex, the nearest painted one that faces about the same way."""
        normals = np.array([v.normal for v in out.data.vertices])
        picked = np.zeros(len(co), np.int8)
        for i, (p, n) in enumerate(zip(co, normals)):
            near = tree.find_n(p, 40)
            picked[i] = kind[next((j for _, j, _ in near if nrm[j] @ n > 0.4), near[0][1])]
        return picked

    return out, coat
