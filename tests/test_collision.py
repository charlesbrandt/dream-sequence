"""collision.py's logic without Blender: names and categories, the verdict per pair and frame, frame runs, the chord of a
pass-through, and the summary text. The geometry (nearest surface, signs, segment hits) needs Blender and is checked by
the known-answer poses in the character-lab (avatar/motion-check/validate.py), not here."""
import sys, unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/dream-sequence/scripts/motion-capture"))
import collision as C  # noqa: E402


class Names(unittest.TestCase):
    def test_side(self):
        self.assertEqual(C.bone_side("hand_l"), "l")
        self.assertEqual(C.bone_side("index_02_r"), "r")
        self.assertIsNone(C.bone_side("pelvis"))
        self.assertIsNone(C.bone_side(None))

    def test_kind(self):
        kinds = {"upperarm_l": "arm", "lowerarm_r": "arm", "hand_l": "arm", "index_01_r": "arm", "thumb_03_l": "arm",
                 "thigh_l": "legs", "calf_r": "legs", "pelvis": "torso", "spine_02": "torso", "neck_01": "torso",
                 "clavicle_r": "torso", "head": "head", "eye_l": "head", "foot_l": None, "ball_r": None, None: None}
        for bone, kind in kinds.items():
            self.assertEqual(C.bone_kind(bone), kind, bone)

    def test_category_is_seen_from_a_side(self):
        self.assertEqual(C.category("lowerarm_r", "l"), "arm_other")     # the other arm
        self.assertIsNone(C.category("hand_l", "l"))                     # the source's own arm is not a target
        self.assertEqual(C.category("thigh_l", "r"), "legs")
        self.assertEqual(C.category("spine_01", "r"), "torso")
        self.assertIsNone(C.category("foot_l", "r"))

    def test_upper_arm_is_an_arm_bone(self):
        self.assertTrue(C.arm_bone("upperarm_r"))
        self.assertFalse(C.arm_bone("thigh_r"))
        self.assertFalse(C.arm_bone(None))


class Verdict(unittest.TestCase):
    def test_resting_contact_passes(self):
        v = C.frame_verdict([0.0, 2.0, 4.9, 5.0], contact_mm=5.0, fail_mm=10.0, min_verts=5)
        self.assertFalse(v["fail"])
        self.assertEqual(v["n_over_contact"], 0)

    def test_one_deep_vertex_is_noise(self):
        v = C.frame_verdict([0.0] * 20 + [40.0], contact_mm=5.0, fail_mm=10.0, min_verts=5)
        self.assertFalse(v["fail"])
        self.assertEqual(v["n_over_fail"], 1)
        self.assertEqual(v["max_mm"], 40.0)

    def test_several_deep_vertices_fail(self):
        v = C.frame_verdict([0.0, 12.0, 12.0, 12.0, 12.0, 12.0], contact_mm=5.0, fail_mm=10.0, min_verts=5)
        self.assertTrue(v["fail"])
        self.assertEqual(v["n_over_fail"], 5)

    def test_over_contact_but_under_fail_is_reported_not_failed(self):
        v = C.frame_verdict([8.0] * 10, contact_mm=5.0, fail_mm=10.0, min_verts=5)
        self.assertFalse(v["fail"])
        self.assertEqual(v["n_over_contact"], 10)

    def test_empty_pair(self):
        v = C.frame_verdict([], contact_mm=5.0, fail_mm=10.0, min_verts=5)
        self.assertFalse(v["fail"])
        self.assertEqual(v["max_mm"], 0.0)


class Runs(unittest.TestCase):
    def test_contiguous_spans(self):
        flags = [(1, False), (2, True), (3, True), (4, False), (5, True)]
        self.assertEqual(C.runs(flags), [(2, 3), (5, 5)])

    def test_open_span_at_the_end(self):
        self.assertEqual(C.runs([(1, True), (2, True)]), [(1, 2)])

    def test_none(self):
        self.assertEqual(C.runs([(1, False), (2, False)]), [])


class Chord(unittest.TestCase):
    def test_depth_is_first_to_last_hit(self):
        self.assertAlmostEqual(C.chord_mm([np.array([0.0, 0, 0]), np.array([0.2, 0, 0])]), 200.0)

    def test_one_hit_is_not_a_pass_through(self):
        self.assertEqual(C.chord_mm([np.array([0.0, 0, 0])]), 0.0)
        self.assertEqual(C.chord_mm([]), 0.0)


class Summary(unittest.TestCase):
    def _result(self, fail_runs, tunnels=()):
        pairs = {
            "hand_l vs torso": dict(max_mm=12.0, max_frame=17, max_bone="hand_l", min_gap_mm=-12.0,
                                    fail_frames=[f for a, b in fail_runs for f in range(a, b + 1)],
                                    fail_runs=fail_runs, tunnels=list(tunnels),
                                    tunnel_max_mm=max([t["chord_mm"] for t in tunnels] or [0.0]),
                                    tunnel_frame=17 if tunnels else None),
            "forearm_l vs torso": dict(max_mm=3.0, max_frame=4, max_bone="lowerarm_l", min_gap_mm=1.0,
                                       fail_frames=[], fail_runs=[], tunnels=[], tunnel_max_mm=0.0, tunnel_frame=None),
        }
        return dict(pairs=pairs, config=dict(contact_mm=5.0, fail_mm=10.0, min_verts=5), n_frames=120,
                    frame_range=(1, 120), seconds=8.4, fail_frames_total=sum(len(p["fail_frames"]) for p in pairs.values()))

    def test_failing_pair_shows_its_frame_ranges(self):
        text = C.summary(self._result([(3, 24)]))
        self.assertIn("FAIL frames 3-24", text)
        self.assertIn("hand_l vs torso", text)
        self.assertIn("pairs failing: 1 of 2", text)

    def test_contact_and_pass_are_distinguished(self):
        text = C.summary(self._result([]))
        self.assertIn("pass (over contact, under fail)", text)
        self.assertIn("pairs failing: 0 of 2", text)

    def test_pass_through_is_listed(self):
        text = C.summary(self._result([(17, 17)], tunnels=[dict(frame=17, chord_mm=42.0, vertex_bone="hand_l")]))
        self.assertIn("pass-through between frames: 1", text)
        self.assertIn("largest 42.0 mm", text)


if __name__ == "__main__":
    unittest.main()
