"""Build a skinned, rigged James in Blender, animate the doorway walk, export every frame.

  blender --background --factory-startup --python blender/rig_james.py -- OUT_DIR

Writes OUT_DIR/james.blend (open it to look at the rig) and OUT_DIR/frames.npz
(deformed body per frame, head placement, paw tips) for walkcat.py to draw.
James walks along +X from the origin; walkcat.py puts him into the shot.
Running this again overwrites james.blend, including any hand edits.
"""
import sys
from math import cos, exp, pi, radians, sin
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).parent))
import gait  # noqa: E402

OUT = Path(sys.argv[sys.argv.index("--") + 1])
FPS, SECONDS = 24, 6.5
VOXEL = 0.0042
SIDES = (("L", 1), ("R", -1))

# Rest-pose joints: (x forward, y half-width, z up).
SPINE = {"pelvis": ((-0.135, 0.205), (-0.045, 0.212)), "spine": ((-0.045, 0.212), (0.045, 0.213)),
         "chest": ((0.045, 0.213), (0.125, 0.225)), "neck": ((0.125, 0.225), (0.190, 0.298)),
         "head": ((0.190, 0.298), (0.230, 0.335))}
FRONT = {"shoulder": (0.108, 0.048, 0.185), "elbow": (0.070, 0.050, 0.108), "wrist": (0.108, 0.052, 0.030),
         "toe": (0.140, 0.052, 0.012)}
HIND = {"hip": (-0.125, 0.050, 0.195), "knee": (-0.085, 0.052, 0.125), "hock": (-0.150, 0.052, 0.062),
        "toe": (-0.095, 0.052, 0.012)}
CONTACT = {"F": 0.118, "B": -0.115}  # the point of each paw that meets the floor
TAIL = [(-0.170, 0.245), (-0.222, 0.263), (-0.272, 0.291), (-0.312, 0.322), (-0.342, 0.352),
        (-0.360, 0.390), (-0.370, 0.430)]
# The same torso cross-sections as assets/gen_shapes.py: (x, half_height, half_width, z_centre).
TORSO = [(-0.19, .030, .030, .012), (-0.165, .068, .066, .010), (-0.11, .090, .082, .004),
         (-0.02, .083, .074, -.004), (0.07, .090, .074, .000), (0.135, .082, .064, .014),
         (0.175, .042, .038, .030)]


# ---------------------------------------------------------------- skin
def ellipsoid(bm, c, r):
    made = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)["verts"]
    for v in made:
        v.co = Vector((c[0] + v.co.x * r[0], c[1] + v.co.y * r[1], c[2] + v.co.z * r[2]))


def capsule(bm, a, b, ra, rb):
    """Balls packed along a to b; the voxel remesh fuses them into one surface."""
    a, b = Vector(a), Vector(b)
    n = max(int((b - a).length / (min(ra, rb) * 0.25)), 2)
    for i in range(n + 1):
        u = i / n
        r = ra + (rb - ra) * u
        ellipsoid(bm, a.lerp(b, u), (r, r, r))


def loft(bm, sections, n=28):
    rings = [[bm.verts.new((x, b * cos(2 * pi * i / n), 0.215 + zc + a * sin(2 * pi * i / n))) for i in range(n)]
             for x, a, b, zc in sections]
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(n):
            bm.faces.new((r0[i], r0[(i + 1) % n], r1[(i + 1) % n], r1[i]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])


def build_skin():
    bm = bmesh.new()
    loft(bm, TORSO)
    capsule(bm, (0.140, 0, 0.240), (0.195, 0, 0.300), 0.048, 0.038)
    for _, s in SIDES:
        at = lambda p: (p[0], p[1] * s, p[2])
        ellipsoid(bm, (-0.122, s * 0.048, 0.188), (0.062, 0.040, 0.072))  # haunch
        ellipsoid(bm, (0.100, s * 0.038, 0.190), (0.045, 0.034, 0.060))   # shoulder
        capsule(bm, at(FRONT["shoulder"]), at(FRONT["elbow"]), 0.033, 0.025)
        capsule(bm, at(FRONT["elbow"]), at(FRONT["wrist"]), 0.025, 0.021)
        capsule(bm, at(HIND["hip"]), at(HIND["knee"]), 0.040, 0.027)
        capsule(bm, at(HIND["knee"]), at(HIND["hock"]), 0.027, 0.020)
        capsule(bm, at(HIND["hock"]), at((-0.115, 0.052, 0.022)), 0.020, 0.020)
        ellipsoid(bm, (CONTACT["F"], s * 0.052, 0.019), (0.035, 0.029, 0.020))
        ellipsoid(bm, (CONTACT["B"], s * 0.052, 0.019), (0.035, 0.029, 0.020))
    for i, ((x0, z0), (x1, z1)) in enumerate(zip(TAIL, TAIL[1:])):
        capsule(bm, (x0, 0, z0), (x1, 0, z1), 0.027 - 0.001 * i, 0.026 - 0.001 * i)
    mesh = bpy.data.meshes.new("james_skin")
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new("james_skin", mesh)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    mesh.remesh_voxel_size = VOXEL
    bpy.ops.object.voxel_remesh()
    mod = ob.modifiers.new("soften", "SMOOTH")
    mod.iterations, mod.factor = 6, 0.6
    bpy.ops.object.modifier_apply(modifier="soften")
    return ob


# ---------------------------------------------------------------- skeleton
def build_skeleton():
    arm = bpy.data.armatures.new("james_rig")
    rig = bpy.data.objects.new("james_rig", arm)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, head, tail, parent=None):
        b = arm.edit_bones.new(name)
        b.head, b.tail = Vector(head), Vector(tail)
        # local X sideways, so a leg locked to X swings only fore and aft
        b.align_roll(Vector((0, 1, 0)).cross((b.tail - b.head).normalized()))
        if parent:
            b.parent = arm.edit_bones[parent]
            b.use_connect = (b.parent.tail - b.head).length < 1e-5
        return b

    prev = None
    for name, ((x0, z0), (x1, z1)) in SPINE.items():
        bone(name, (x0, 0, z0), (x1, 0, z1), prev)
        prev = name
    arm.edit_bones["head"].use_connect = False  # or it cannot be held still apart from the neck
    for side, s in SIDES:
        at = lambda p: (p[0], p[1] * s, p[2])
        bone(f"upperarm.{side}", at(FRONT["shoulder"]), at(FRONT["elbow"]), "chest")
        bone(f"forearm.{side}", at(FRONT["elbow"]), at(FRONT["wrist"]), f"upperarm.{side}")
        bone(f"forepaw.{side}", at(FRONT["wrist"]), at(FRONT["toe"]), f"forearm.{side}")
        bone(f"thigh.{side}", at(HIND["hip"]), at(HIND["knee"]), "pelvis")
        bone(f"shank.{side}", at(HIND["knee"]), at(HIND["hock"]), f"thigh.{side}")
        bone(f"hindpaw.{side}", at(HIND["hock"]), at(HIND["toe"]), f"shank.{side}")
    prev = "pelvis"
    for i, ((x0, z0), (x1, z1)) in enumerate(zip(TAIL, TAIL[1:])):
        bone(f"tail{i}", (x0, 0, z0), (x1, 0, z1), prev)
        prev = f"tail{i}"
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def bind(skin, rig):
    """Blender's automatic weights. They are unreliable on very small meshes, so scale up to do it."""
    big = Matrix.Scale(10, 4)
    skin.data.transform(big)
    rig.data.transform(big)
    bpy.ops.object.select_all(action="DESELECT")
    skin.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    skin.data.transform(big.inverted())
    rig.data.transform(big.inverted())
    loose = sum(1 for v in skin.data.vertices if sum(g.weight for g in v.groups) < 1e-3)
    if loose:
        raise SystemExit(f"automatic weights left {loose} vertices unbound")


def add_targets(rig):
    """An empty per paw for the ankle and one for the toe; the legs solve toward them."""
    targets = {}
    for side, _ in SIDES:
        for end, lower, paw_bone in (("F", "forearm", "forepaw"), ("B", "shank", "hindpaw")):
            key = end + side
            pair = []
            for what in ("ankle", "toe"):
                e = bpy.data.objects.new(f"{what}.{key}", None)
                e.empty_display_size = 0.015
                bpy.context.collection.objects.link(e)
                pair.append(e)
            targets[key] = pair
            solver = rig.pose.bones[f"{lower}.{side}"].constraints.new("IK")
            solver.target, solver.chain_count = pair[0], 2
            solver.use_stretch = False
            aim = rig.pose.bones[f"{paw_bone}.{side}"].constraints.new("DAMPED_TRACK")
            aim.target, aim.track_axis = pair[1], "TRACK_Y"
        for name in ("upperarm", "forearm", "thigh", "shank"):
            pb = rig.pose.bones[f"{name}.{side}"]
            pb.lock_ik_y = pb.lock_ik_z = True
            pb.ik_stretch = 0.0
    # the head is aimed at its own target, so the body's rise and twist stay out of it
    e = bpy.data.objects.new("head_at", None)
    e.empty_display_size = 0.03
    bpy.context.collection.objects.link(e)
    targets["head"] = e
    aim = rig.pose.bones["neck"].constraints.new("DAMPED_TRACK")
    aim.target, aim.track_axis = e, "TRACK_Y"
    for kind in ("COPY_LOCATION", "COPY_ROTATION"):
        rig.pose.bones["head"].constraints.new(kind).target = e
    return targets


# ---------------------------------------------------------------- animation
def turn(rig, name, move=(0, 0, 0), pitch=0.0, yaw=0.0, roll=0.0):
    """Pose a bone by rig-space amounts. pitch: nose up. yaw: nose to the left. degrees, metres."""
    pb = rig.pose.bones[name]
    rest = pb.bone.matrix_local
    head = Matrix.Translation(pb.bone.head_local)
    spin = (Matrix.Rotation(radians(yaw), 4, "Z") @ Matrix.Rotation(radians(-pitch), 4, "Y")
            @ Matrix.Rotation(radians(roll), 4, "X"))
    pb.matrix_basis = rest.inverted() @ Matrix.Translation(Vector(move)) @ head @ spin @ head.inverted() @ rest


def animate(rig, targets):
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 0, round(SECONDS * FPS) - 1
    for i in range(scene.frame_end + 1):
        t = i / FPS
        p, go = gait.phase(t), gait.energy(t)
        x = gait.body(p)
        front, hind = gait.support(p, ("FL", "FR")), gait.support(p, ("BL", "BR"))
        hips_side, front_side = gait.sway(p, ("BL", "BR")), gait.sway(p, ("FL", "FR"))
        after = t - gait.END + 0.5
        settle = exp(-3.5 * after) * sin(9 * after) if after > 0 else 0.0  # a small give on stopping
        gather = sin(pi * min(max((t - 0.35) / 0.8, 0.0), 1.0))           # a dip before setting off
        breathe = sin(2 * pi * 0.45 * t)

        rig.location = (x, 0, 0)
        hip_z = 0.0050 * hind * go - 0.010 * gather - 0.006 * settle
        turn(rig, "pelvis", move=(0, 0.007 * hips_side * go, hip_z - 0.004),
             pitch=-1.2 * hind * go, yaw=4.5 * hips_side * go, roll=3.0 * hips_side * go)
        turn(rig, "spine", yaw=-4.0 * hips_side * go, pitch=1.4 * (front - hind) * go + 0.5 * breathe)
        turn(rig, "chest", move=(0, 0, 0.0045 * front * go), yaw=-3.0 * front_side * go,
             roll=-3.0 * hips_side * go + 1.5 * front_side * go, pitch=1.0 * front * go)
        look = gait.smooth((t - 5.3) / 0.9)  # looks up once stopped
        # Walking cats hold the head actively: about 1.5 cm of rise and fall and 3 degrees of pitch
        # (Zubair et al. 2016). Twice a stride up and down, once side to side.
        bob = cos(4 * pi * (p - gait.OFFSET["FL"] - 0.9)) * go
        e = targets["head"]
        rest = rig.data.bones["head"]
        e.location = rest.head_local + Vector((x, 0.003 * front_side * go, -0.010 * go + 0.004 * bob))
        spin = (Matrix.Rotation(radians(9 * look), 3, "Z") @ Matrix.Rotation(radians(3 * go - 9 * look - 1.0 * bob), 3, "Y")
                @ Matrix.Rotation(radians(-6 * look), 3, "X"))
        e.rotation_euler = (spin @ rest.matrix_local.to_3x3()).to_euler()
        e.keyframe_insert("location", frame=i)
        e.keyframe_insert("rotation_euler", frame=i)
        # the tail carries the hips' swing outward, each joint a little later than the one before
        for k in range(len(TAIL) - 1):
            lag = gait.phase(t - 0.07 * (k + 1))
            then = gait.energy(t - 0.07 * (k + 1))
            swing = gait.sway(lag, ("BL", "BR")) * then
            idle = sin(2 * pi * 0.4 * t - 0.6 * k)
            turn(rig, f"tail{k}", yaw=-(3.0 + 1.3 * k) * swing + 1.6 * idle * (k / 3),
                 pitch=(1.5 - 0.4 * k) * then + (2.5 * gait.smooth((t - 4.6) / 1.4) if k > 2 else 0.0))

        for side, s in SIDES:
            for end in "FB":
                key = end + side
                spot, lift, _ = gait.paw(key, p)
                heel, curl, reach = gait.paw_shape(key, p)
                base = Vector((CONTACT[end] + spot, s * 0.052, lift))
                joint, toe = (FRONT["wrist"], FRONT["toe"]) if end == "F" else (HIND["hock"], HIND["toe"])
                to_toe = Vector((toe[0] - CONTACT[end], 0, toe[2]))
                sole = Vector((joint[0] - toe[0], 0, joint[2] - toe[2]))  # toe to wrist or hock
                heel_deg, curl_deg, reach_deg = (34, 42, 10) if end == "F" else (22, 24, 6)
                # the heel rolls up about the toes, then the paw folds under as it swings
                raised = Matrix.Rotation(radians(heel_deg * heel), 3, "Y") @ sole
                pivot = base + to_toe + raised
                bend = Matrix.Rotation(radians(heel_deg * heel + curl_deg * curl - reach_deg * reach), 3, "Y")
                ankle, tip = targets[key]
                ankle.location, tip.location = pivot, pivot - bend @ sole
                ankle.keyframe_insert("location", frame=i)
                tip.keyframe_insert("location", frame=i)
                # shoulder blades and hips slide with the leg and ride up under the weight
                # the front leg is nearly straight at rest, so the shoulder sits lower
                # while walking; otherwise the elbow snaps straight under him
                slide, ride, crouch = (0.24, 0.005, 0.009) if end == "F" else (0.12, 0.005, 0.0)
                top = f"{'upperarm' if end == 'F' else 'thigh'}.{side}"
                turn(rig, top, move=(slide * (spot - x), 0, (ride * gait.carry(key, p) - crouch) * go))
                rig.pose.bones[top].keyframe_insert("location", frame=i)
        rig.keyframe_insert("location", frame=i)
        for pb in rig.pose.bones:
            if pb.name.split(".")[0] in ("upperarm", "forearm", "thigh", "shank", "forepaw", "hindpaw"):
                continue
            pb.keyframe_insert("location", frame=i)
            pb.keyframe_insert("rotation_quaternion", frame=i)


# ---------------------------------------------------------------- paint
def paint(co):
    """Coat colour for each rest-pose vertex: 0 orange, 1 dark, 2 cream."""
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    rng = np.random.default_rng(3)
    wob = np.sin(y * 70 + z * 45) * 0.35 + rng.normal(0, 0.05, len(x))
    kind = np.zeros(len(x), np.int8)
    band = np.sin(x * 95 + np.sin(z * 22) * 1.1 + wob) > 0.45
    kind[band & (z > 0.200) & (x < 0.13) & (x > -0.19)] = 1
    legs = (z < 0.145) & (x > -0.175)
    kind[legs & (np.sin(z * 150) > 0.55) & (z > 0.045)] = 1
    belly = (z < 0.162 + np.maximum(x - 0.05, 0) * 0.55) & (z > 0.115) & (np.abs(y) < 0.050) & (x > -0.09) & (x < 0.17)
    kind[belly] = 2
    bib = (x > 0.140) & (z < 0.215 + (x - 0.14) * 1.1) & (z > 0.14)
    kind[bib] = 2
    kind[z < 0.037] = 2
    tail = x < -0.19
    along = np.clip((-0.19 - x) * 0.9 + (z - 0.25), 0, None)
    kind[tail] = np.where((np.sin(along[tail] * 165) > 0.35) | (z[tail] > 0.415), 1, 0)
    return kind


def export(skin, rig):
    scene = bpy.context.scene
    n = scene.frame_end + 1
    skin.data.calc_loop_triangles()
    tris = np.array([t.vertices for t in skin.data.loop_triangles], np.uint32)
    rest = np.array([v.co for v in skin.data.vertices], np.float32)
    head_rest = rig.pose.bones["head"].bone.matrix_local.copy()
    pos, nrm, head, tips = [], [], [], []
    for i in range(n):
        scene.frame_set(i)
        dg = bpy.context.evaluated_depsgraph_get()
        ob = skin.evaluated_get(dg)
        mesh = ob.to_mesh()
        world = ob.matrix_world
        pos.append(np.array([world @ v.co for v in mesh.vertices], np.float32))
        nrm.append(np.array([world.to_3x3() @ v.normal for v in mesh.vertices], np.float32))
        ob.to_mesh_clear()
        r = rig.evaluated_get(dg)
        head.append(np.array(r.matrix_world @ r.pose.bones["head"].matrix @ head_rest.inverted()))
        tips.append([r.matrix_world @ r.pose.bones[f"{'fore' if k[0] == 'F' else 'hind'}paw.{k[1]}"].tail
                     for k in ("FL", "FR", "BL", "BR")])
    np.savez(OUT / "frames.npz", pos=np.array(pos), nrm=np.array(nrm), tris=tris, kind=paint(rest),
             head=np.array(head), tips=np.array(tips, np.float32), fps=FPS)
    print(f"exported {n} frames, {len(rest)} vertices, {len(tris)} triangles")


def save(skin):
    """Writes OUT/james.blend, with something to look at when opened: coat colours and a floor."""
    colours = ((0.89, 0.37, 0.05, 1), (0.50, 0.11, 0.01, 1), (0.95, 0.85, 0.64, 1))
    for c in colours:
        m = bpy.data.materials.new("coat")
        m.diffuse_color = c
        skin.data.materials.append(m)
    kind = paint(np.array([v.co for v in skin.data.vertices], np.float32))
    for poly in skin.data.polygons:
        poly.material_index = int(np.bincount(kind[list(poly.vertices)], minlength=3).argmax())
    bpy.ops.mesh.primitive_plane_add(size=2.5, location=(0.4, 0, 0))
    bpy.context.scene.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "james.blend"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    skin = build_skin()
    rig = build_skeleton()
    bind(skin, rig)
    targets = add_targets(rig)
    animate(rig, targets)
    export(skin, rig)
    save(skin)


if __name__ == "__main__":
    main()
