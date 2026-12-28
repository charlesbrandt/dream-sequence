"""Map wrists and fingers from the captured MHR skeleton onto MPFB's game_engine rig.

    hands = fingers.HandMap(source_armature, mpfb_rig)   # once, on any frame
    hands.apply(frame)            # after the arm bones are posed, each frame

The source may be the captured GLB (bone_NNN) or a BVH from to_bvh.py (joint_NNN).
Each target bone takes the source joint's turn from rest, after the two rest poses
are lined up segment by segment (direction, plus the palm's normal for the roll).
Segment directions therefore match the source; fingertip contacts do not have to,
because the two hands have different proportions.
"""
import bpy
from mathutils import Matrix

SEG = ("01", "02", "03")
# MHR right-hand joints: base, middle, end, tip. The left hand is the same + 36.
# Not used: 43 (pinky metacarpal) and 60 (thumb root), which MPFB has no bone for;
# their motion still reaches the bones below them, because turns are taken in world space.
CHAINS = {"thumb": (61, 62, 63, 64), "index": (56, 57, 58, 59), "middle": (52, 53, 54, 55),
          "ring": (48, 49, 50, 51), "pinky": (44, 45, 46, 47)}
WRIST = {"r": 42, "l": 78}
OFFSET = {"r": 0, "l": 36}


def source_bone(arm, i):
    for name in (f"bone_{i:03d}", f"joint_{i:03d}"):
        if name in arm.data.bones:
            return name
    raise KeyError(f"no joint {i} in {arm.name}: fingers need an MHR skeleton")


def frame(direction, normal):
    y = direction.normalized()
    z = (normal - y * normal.dot(y)).normalized()
    return Matrix((y.cross(z), y, z)).transposed()


class HandMap:
    def __init__(self, source, rig):
        self.source, self.rig = source, rig
        sw = source.matrix_world
        t = rig.data.bones
        self.links = []   # (target bone, source bone, fix), parents before children
        for side in "lr":
            def s(i):
                return sw @ source.data.bones[source_bone(source, i)].head_local

            def chain(f):
                return [i + OFFSET[side] for i in CHAINS[f]]

            wrist = WRIST[side]
            ns = (s(chain("index")[0]) - s(wrist)).cross(s(chain("pinky")[0]) - s(wrist))
            hand = f"hand_{side}"
            th = t[hand].head_local
            nt = (t[f"index_01_{side}"].head_local - th).cross(t[f"pinky_01_{side}"].head_local - th)

            def link(tb, si, tdir, sdir):
                align = frame(sdir, ns) @ frame(tdir, nt).inverted()
                srest = (sw @ source.data.bones[source_bone(source, si)].matrix_local).to_3x3().normalized()
                self.links.append((tb, source_bone(source, si),
                                   srest.inverted() @ align @ t[tb].matrix_local.to_3x3()))

            link(hand, wrist, t[f"middle_01_{side}"].head_local - th, s(chain("middle")[0]) - s(wrist))
            for f, _ in CHAINS.items():
                joints = chain(f)
                for n, seg in enumerate(SEG):
                    tb = f"{f}_{seg}_{side}"
                    head = t[tb].head_local
                    tail = t[f"{f}_{SEG[n + 1]}_{side}"].head_local if n < 2 else t[tb].tail_local
                    link(tb, joints[n], tail - head, s(joints[n + 1]) - s(joints[n]))

    def apply(self, frame_number=None):
        """Pose hands and fingers from the source's current pose. Call after the arms are posed."""
        bpy.context.view_layer.update()
        W = self.source.matrix_world
        unrig = self.rig.matrix_world.to_3x3().normalized().inverted()
        posed = {}
        for tb, sb, fix in self.links:
            p = self.rig.pose.bones[tb]
            want = unrig @ (W @ self.source.pose.bones[sb].matrix).to_3x3().normalized() @ fix
            parent = p.parent
            parent_posed = posed.get(parent.name, parent.matrix.to_3x3().normalized())
            rest = parent.bone.matrix_local.to_3x3().inverted() @ p.bone.matrix_local.to_3x3()
            q = (rest.inverted() @ parent_posed.inverted() @ want).to_quaternion()
            p.rotation_mode = "QUATERNION"
            q.make_compatible(p.rotation_quaternion)
            p.rotation_quaternion = q
            posed[tb] = want
            if frame_number is not None:
                p.keyframe_insert("rotation_quaternion", frame=frame_number)
