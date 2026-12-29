"""The shared joint-name tables in dreamkit/joints.py: consistency, not the verification notes."""

import unittest

from dreamkit import joints as J


class Tables(unittest.TestCase):
    def test_every_skeleton_names_the_leg_joints(self):
        for key in J.SKELETONS:
            for std in J.LEG_NAMES:
                with self.subTest(skeleton=key, joint=std):
                    self.assertIsNotNone(J.native(key, std))

    def test_names_are_soma_names_and_unique_per_form(self):
        # Skeleton.__post_init__ raises on a non-SOMA or repeated name; this checks it stays so.
        for key, skel in J.SKELETONS.items():
            for form, table in skel.forms.items():
                named = [std for std in table.values() if std is not None]
                with self.subTest(skeleton=key, form=form):
                    self.assertEqual(len(named), len(set(named)))
                    self.assertTrue(set(named) <= set(J.SOMA_NAMES))

    def test_left_and_right_are_paired(self):
        # A named Left joint has a named Right counterpart, and the reverse, in every skeleton.
        for key, skel in J.SKELETONS.items():
            named = set(skel.named())
            for std in named:
                other = std.replace("Left", "Right") if "Left" in std else std.replace("Right", "Left") if "Right" in std else None
                if other:
                    with self.subTest(skeleton=key, joint=std):
                        self.assertIn(other, named)

    def test_soma_order_has_77_names(self):
        self.assertEqual(len(J.SOMA_NAMES), 77)
        self.assertEqual(len(set(J.SOMA_NAMES)), 77)

    def test_unknown_names_raise(self):
        with self.assertRaises(KeyError):
            J.native("cmu", "NoSuchJoint")
        with self.assertRaises(KeyError):
            J.standard("nope", "Hips")


class Mhr(unittest.TestCase):
    def test_every_index_round_trips_in_both_forms(self):
        for i in range(J.MHR_COUNT):
            for form in ("bvh", "glb"):
                with self.subTest(index=i, form=form):
                    self.assertEqual(J.mhr_index(J.mhr_native(i, form)), i)

    def test_named_joints_use_the_numbers_the_scripts_used(self):
        # The numbers feet.py, fingers.py and sidebyside.py used before the table existed.
        self.assertEqual(J.mhr_index("Hips"), 1)
        self.assertEqual([J.mhr_index(n) for n in ("LeftLeg", "LeftShin", "LeftFoot", "LeftToeBase")], [2, 3, 4, 8])
        self.assertEqual([J.mhr_index(n) for n in ("RightLeg", "RightShin", "RightFoot", "RightToeBase")], [18, 19, 20, 24])
        self.assertEqual([J.mhr_index(n) for n in ("Spine1", "Spine2", "Chest", "Neck1", "Head")], [34, 35, 37, 110, 113])
        self.assertEqual(J.mhr_index("RightHand"), 42)
        self.assertEqual(J.mhr_index("LeftHand"), 78)

    def test_file_names_per_form(self):
        self.assertEqual(J.mhr_native(0, "bvh"), "body_world")
        self.assertEqual(J.mhr_native(1, "bvh"), "Hips")
        self.assertEqual(J.mhr_native(1, "glb"), "bone_001")
        self.assertEqual(J.mhr_native(61, "bvh"), "joint_061")
        self.assertEqual(J.native("mhr", "LeftLeg", "glb"), "bone_002")

    def test_unnamed_joints_keep_their_numbers(self):
        self.assertIsNone(J.standard("mhr", "joint_007"))
        self.assertIsNone(J.standard("mhr", "joint_061"))
        self.assertEqual(J.mhr_native(61, "bvh"), "joint_061")

    def test_finger_chains_for_left_are_right_plus_offset(self):
        for finger in J.MHR_FINGERS:
            with self.subTest(finger=finger):
                right = J.mhr_chain(finger, "r")
                self.assertEqual(J.mhr_chain(finger, "l"), tuple(i + J.MHR_LEFT_OFFSET for i in right))

    def test_out_of_range_index_is_an_error(self):
        with self.assertRaises(KeyError):
            J.mhr_native(J.MHR_COUNT, "bvh")


if __name__ == "__main__":
    unittest.main()
