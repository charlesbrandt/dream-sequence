"""Known cases for the overlap check:  python3 test_collide.py"""
import unittest

from collide import Checker
from lib import Assets, R, S, T

A = Assets(build=False)


def depth(a, ma, b, mb):
    hits = Checker(A.meshes).frame([("a", A.parts[a][0], ma, 0), ("b", A.parts[b][0], mb, 1)])
    return hits[0][2] if hits else 0.0


class Overlap(unittest.TestCase):
    def test_rod_through_a_sill(self):
        d = depth("block", S(1.5, 0.36, 0.06), "rod", T(0, 0, -0.2) @ S(0.026, 0.026, 0.4))
        self.assertAlmostEqual(d, 0.026, delta=0.006)

    def test_apart_and_touching_are_clear(self):
        self.assertEqual(depth("block", I, "block", T(2, 0, 0)), 0)
        self.assertEqual(depth("block", I, "block", T(1.0, 0, 0)), 0)

    def test_walking_through_the_arch_is_clear(self):
        self.assertEqual(depth("door", I, "ball", T(0, 0, 0.2) @ S(0.08)), 0)

    def test_the_solid_part_of_the_door_is_not(self):
        self.assertGreater(depth("door", I, "ball", T(0.35, 0, 0.2) @ S(0.08)), 0.015)

    def test_biscuit_resting_on_a_plate_is_clear(self):
        self.assertEqual(depth("plate", I, "biscuit_body", T(0.02, 0.01, 0.010)), 0)

    def test_depth_on_a_hollowed_shape(self):
        # a slim rod pushed 2 cm in from the door's side edge, clear of the arch
        d = depth("door", I, "rod", T(0.43, 0, 1.0) @ R("y", 90) @ S(0.02, 0.02, 0.2))
        self.assertAlmostEqual(d, 0.02, delta=0.006)

    def test_nothing_inside_a_plate_that_is_above_it(self):
        self.assertEqual(depth("plate", I, "ball", T(0, 0, 0.04) @ S(0.02)), 0)

    def test_shallow_contact_is_measured_as_shallow(self):
        d = depth("plate", I, "biscuit_body", T(0.006, -0.014, 0.008) @ S(1.28, 1.28, 1))
        self.assertLess(d, 0.004)


I = T()
if __name__ == "__main__":
    unittest.main()
