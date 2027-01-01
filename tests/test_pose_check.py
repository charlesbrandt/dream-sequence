"""pose_check.py on a generated rig: each check flags the fault it is for and passes a natural pose. No footage, no Blender.

A made-up skeleton with the MPFB game_engine bone names is posed by forward kinematics, so every test knows the
angle it put in. The export format is the one pose_export.py writes, so the same loader reads real files.
"""
import sys, unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/dream-sequence/scripts/motion-capture"))
import pose_check as pc  # noqa: E402

# name, parent, rest head (m); the bone's Y runs from its head towards its child's head, or up for leaves
BONES_DEFAULT = [
    ("Root", None, (0, 0, 0.0)), ("pelvis", "Root", (0, 0, 1.0)), ("spine_01", "pelvis", (0, 0, 1.1)),
    ("spine_02", "spine_01", (0, 0, 1.2)), ("spine_03", "spine_02", (0, 0, 1.3)),
    ("neck_01", "spine_03", (0, 0, 1.5)), ("head", "neck_01", (0, 0, 1.6)),
    ("clavicle_l", "spine_03", (0.02, 0, 1.42)), ("upperarm_l", "clavicle_l", (0.17, 0, 1.42)),
    ("lowerarm_l", "upperarm_l", (0.45, 0, 1.42)), ("hand_l", "lowerarm_l", (0.70, 0, 1.42)),
    ("clavicle_r", "spine_03", (-0.02, 0, 1.42)), ("upperarm_r", "clavicle_r", (-0.17, 0, 1.42)),
    ("lowerarm_r", "upperarm_r", (-0.45, 0, 1.42)), ("hand_r", "lowerarm_r", (-0.70, 0, 1.42)),
    ("thigh_l", "pelvis", (0.09, 0, 0.9)), ("calf_l", "thigh_l", (0.09, 0, 0.5)), ("foot_l", "calf_l", (0.09, 0, 0.08)),
    ("thigh_r", "pelvis", (-0.09, 0, 0.9)), ("calf_r", "thigh_r", (-0.09, 0, 0.5)), ("foot_r", "calf_r", (-0.09, 0, 0.08)),
]


def frame_for(y):
    """A right-handed frame with Y along y: columns X, Y, Z."""
    y = np.asarray(y, float) / np.linalg.norm(y)
    ref = np.array([0, 1.0, 0]) if abs(y[1]) < 0.9 else np.array([1.0, 0, 0])
    x = np.cross(ref, y)
    x /= np.linalg.norm(x)
    return np.stack([x, y, np.cross(x, y)], axis=1)


def rot(axis, deg):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + s * K + (1 - c) * K @ K


def rig(F, local=None, bones=None):
    """Pose the rig: local maps a bone name to a per-frame list of rotations in the bone's own rest frame."""
    BONES = bones or BONES_DEFAULT
    local = local or {}
    names = [b[0] for b in BONES]
    index = {n: i for i, n in enumerate(names)}
    parent = np.array([index[p] if p else -1 for _, p, _ in BONES])
    h0 = np.array([b[2] for b in BONES], float)
    # rest frames: Y towards the first child, or up for a leaf
    R0 = np.zeros((len(BONES), 3, 3))
    for i, (n, p, _) in enumerate(BONES):
        kids = [j for j, (_, q, _) in enumerate(BONES) if q == n]
        y = h0[kids[0]] - h0[i] if kids else np.array([0, 0, 1.0])
        if n in ("upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r"):
            y = h0[kids[0]] - h0[i]
        R0[i] = frame_for(y)
    posed_rot = np.zeros((F, len(BONES), 3, 3))
    posed_head = np.zeros((F, len(BONES), 3))
    for i in range(len(BONES)):
        n = names[i]
        Dseq = local.get(n, [np.eye(3)] * F)
        D = np.array(Dseq)
        if parent[i] < 0:
            posed_rot[:, i] = R0[i] @ D
            posed_head[:, i] = h0[i]
            continue
        p = parent[i]
        rel0 = R0[p].T @ R0[i]
        posed_rot[:, i] = posed_rot[:, p] @ rel0 @ D
        posed_head[:, i] = posed_head[:, p] + np.einsum("fab,b->fa", posed_rot[:, p], R0[p].T @ (h0[i] - h0[p]))
    return dict(names=names, parent=parent, rest_head=h0, rest_rot=R0, frames=np.arange(F),
                posed_head=posed_head, posed_rot=posed_rot)


def pose(F=10, local=None, bones=None):
    return pc.Pose(**rig(F, local, bones))


def by_name(results, name):
    return next(r for r in results if r.name == name)


class Maths(unittest.TestCase):
    def test_twist_and_swing_split(self):
        s, t = pc.swing_twist_y(rot([0, 1, 0], 30))
        self.assertAlmostEqual(float(t), 30, places=6)
        self.assertAlmostEqual(float(s), 0, places=6)
        s, t = pc.swing_twist_y(rot([1, 0, 0], 40))
        self.assertAlmostEqual(float(s), 40, places=6)
        self.assertAlmostEqual(float(t), 0, places=6)

    def test_geodesic_and_quat_roundtrip(self):
        R = rot([0.3, 1, -0.2], 77)
        self.assertAlmostEqual(float(pc.geodesic(R)), 77, places=6)
        q = pc.quat(R)
        self.assertAlmostEqual(float(np.linalg.norm(q)), 1, places=9)


class Interface(unittest.TestCase):
    def test_rest_pose_passes_everything(self):
        results, skipped = pc.run_all(pose(5))
        self.assertEqual(skipped, [])
        self.assertEqual(pc.failures(results), [])
        for r in results:
            if r.name.startswith("self_clearance") or r.name == "jump":
                continue                      # a distance, and a turn between frames: checked below
            self.assertFalse(np.any(np.nan_to_num(r.value) > 1e-6), r.name)
        for r in results:
            if r.name.startswith("self_clearance"):
                self.assertFalse(r.flag.any(), r.name)
                self.assertAlmostEqual(float(r.value[0]), r.detail["rest_clearance_m"], places=9)

    def test_residual_and_spread(self):
        D = {"clavicle_l": [rot([0, 1, 0], 40)] * 4}
        results, _ = pc.run_all(pose(4, D))
        r = by_name(results, "clavicle_roll:clavicle_l")
        self.assertAlmostEqual(float(r.value[0]), 40, places=6)
        self.assertAlmostEqual(float(r.residual[0]), 5, places=6)   # 40 - 35
        self.assertTrue(r.flag[0])
        spread = pc.spread(r, 0)
        self.assertAlmostEqual(sum(spread.values()), 5, places=6)   # residual is fully shared out
        self.assertGreater(spread["clavicle_l"], spread["spine_03"])
        self.assertIsNotNone(r.source)
        self.assertFalse(r.verified)                                  # nothing here is verified at source

    def test_report_is_json_safe(self):
        import json
        results, skipped = pc.run_all(pose(3))
        json.dumps(pc.report(results, skipped), default=float)


class Checks(unittest.TestCase):
    def test_clavicle_swing_flags_girdle_fault(self):
        # a clavicle turned 90 deg about the spine in the horizontal plane: the stand-headturn fault, in essence
        # local X of the clavicle is the vertical, so this turns the girdle about the spine in the horizontal plane
        results, _ = pc.run_all(pose(3, {"clavicle_l": [rot([1, 0, 0], 90)] * 3}))
        r = by_name(results, "clavicle_swing:clavicle_l")
        self.assertTrue(r.flag.all())
        self.assertAlmostEqual(float(r.value[0]), 90, places=5)
        self.assertGreater(abs(float(by_name(results, "girdle_vs_hips").value[0])), 30)  # a line folds to 0..90

    def test_lumbar_and_cervical_axial_limits(self):
        results, _ = pc.run_all(pose(2, {"spine_01": [rot([0, 1, 0], 10)] * 2,
                                         "spine_02": [rot([0, 1, 0], 10)] * 2,
                                         "neck_01": [rot([0, 1, 0], 50)] * 2,
                                         "head": [rot([0, 1, 0], 50)] * 2}))
        lumbar = by_name(results, "axial_lumbar")
        self.assertAlmostEqual(float(lumbar.residual[0]), 20 - 15.3, places=5)
        cervical = by_name(results, "axial_cervical")
        self.assertTrue(cervical.flag[0])                             # neck and head together: 100 deg over 85
        self.assertAlmostEqual(float(cervical.value[0]), 100, places=5)
        self.assertAlmostEqual(float(cervical.residual[0]), 15, places=5)

    def test_arm_across_torso_is_flagged_against_rest(self):
        # left upper arm turned 180 deg about its own Z (the fore-aft axis): it points medially through the torso
        results, _ = pc.run_all(pose(2, {"upperarm_l": [rot([0, 0, 1], 180)] * 2}))
        r = by_name(results, "self_clearance:upperarm_l")
        self.assertTrue(r.flag.all())

    def test_frame_jump_is_flagged_at_the_frame(self):
        seq = [np.eye(3)] * 3 + [rot([0, 0, 1], 60)] * 3
        results, _ = pc.run_all(pose(6, {"upperarm_l": seq}))
        j = by_name(results, "jump")
        self.assertTrue(j.flag[3])
        self.assertFalse(j.flag[1])
        self.assertAlmostEqual(float(j.value[3]), 60, places=5)

    def test_scapulohumeral_ratio(self):
        # arm 60 deg up, clavicle 30 deg: ratio 2, inside the band; clavicle 0: no answer (NaN), not a flag
        results, _ = pc.run_all(pose(2, {"upperarm_l": [rot([0, 0, 1], 60)] * 2,
                                         "clavicle_l": [rot([0, 0, 1], 30)] * 2}))
        r = by_name(results, "scapulohumeral:l")
        self.assertAlmostEqual(float(r.value[0]), 2, places=2)
        self.assertFalse(r.flag[0])
        results, _ = pc.run_all(pose(2, {"upperarm_l": [rot([0, 0, 1], 60)] * 2}))
        r = by_name(results, "scapulohumeral:l")
        self.assertTrue(np.isnan(r.value[0]))
        self.assertFalse(r.flag[0])

    def test_mirror_rest_flags_an_asymmetric_source(self):
        bones = [tuple(b) for b in BONES_DEFAULT]
        n, p, (x, y, z) = bones[8]
        bones[8] = (n, p, (0.30, y, z))      # left upper arm offset 13 cm against its mirror
        results, _ = pc.run_all(pose(2, bones=bones))
        self.assertTrue(by_name(results, "mirror_rest").flag.all())


class Loader(unittest.TestCase):
    def test_npz_round_trip(self):
        import tempfile
        data = rig(3, {"clavicle_l": [rot([0, 1, 0], 40)] * 3})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pose.npz"
            np.savez(path, names=np.array(data["names"]), parent=data["parent"], rest_head=data["rest_head"],
                     rest_rot=data["rest_rot"], frames=data["frames"], posed_head=data["posed_head"],
                     posed_rot=data["posed_rot"])
            p = pc.Pose.load(path)
            results, _ = pc.run_all(p)
            self.assertAlmostEqual(float(by_name(results, "clavicle_roll:clavicle_l").value[0]), 40, places=5)


if __name__ == "__main__":
    unittest.main()
