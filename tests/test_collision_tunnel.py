"""Known answers for collision.py's pass-through rules (no Blender). Synthetic convex bodies and analytic paths:

1. A path that goes round a convex body (a sphere) while its straight chord cuts it: the "chord" rule flags it, the
   "substep" rule does not (the real path stays outside).
2. A fast real tunnelling (a 9 cm plate swept across between two frames): both rules flag it, the substep depth is the
   plate's depth at the sampled pose.
3. A curved path that enters the sphere mid-interval while its chord misses it: the "chord" rule misses it, the
   "substep" rule flags it at the deepest sub-pose.
4. Limit: a dip narrower than the sub-interval spacing is missed (documented, not a bug to fix here).

The substep decision is the same code run() uses: interval_worst() over the depths at the N-1 interior poses, and the
both-ends-outside test. The geometry here is analytic; run() takes the same depths from Blender's BVH at sub-frames.
"""
import sys, unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/dream-sequence/scripts/motion-capture"))
import collision as C  # noqa: E402

R_MM = 50.0


def sphere_depth_mm(p_mm):
    """Depth inside a sphere of radius R_MM at the origin (mm, 0 outside)."""
    return max(0.0, R_MM - float(np.linalg.norm(p_mm)))


def slab_depth_mm(p_mm, half=45.0):
    """Depth inside a slab |x| <= half (mm, 0 outside), infinite in y and z."""
    return max(0.0, half - abs(float(p_mm[0])))


def sphere_hits_m(p0_mm, p1_mm):
    """Surface hits (metres, along the segment) of the straight chord with the sphere of radius R_MM."""
    p0, p1 = np.asarray(p0_mm, float), np.asarray(p1_mm, float)
    d = p1 - p0
    a, b, c = d @ d, 2 * p0 @ d, p0 @ p0 - R_MM ** 2
    disc = b * b - 4 * a * c
    if disc <= 0:
        return []
    s = np.sqrt(disc)
    out = []
    for t in sorted(((-b - s) / (2 * a), (-b + s) / (2 * a))):
        if 0.0 <= t <= 1.0:
            out.append((p0 + t * d) / 1000.0)
    return out


def slab_hits_m(p0_mm, p1_mm, half=45.0):
    p0, p1 = np.asarray(p0_mm, float), np.asarray(p1_mm, float)
    out = []
    if p0[0] == p1[0]:
        return out
    for x in (-half, half):
        t = (x - p0[0]) / (p1[0] - p0[0])
        if 0.0 <= t <= 1.0:
            out.append((p0 + t * (p1 - p0)) / 1000.0)
    return sorted(out, key=lambda h: float(np.linalg.norm(h - out[0])))


def substep_flags(path, depth_fn, n, fail_mm=10.0):
    """The substep rule for one vertex over one frame interval: path(t) gives the position at t in [0, 1]; the ends must
    be outside; the interior poses are t = i/n. Returns (flagged, deepest depth, the pose t where it is)."""
    p0, p1 = path(0.0), path(1.0)
    if depth_fn(p0) > 0 or depth_fn(p1) > 0:
        return False, 0.0, None
    ts = [i / n for i in range(1, n)]
    dm = np.array([[depth_fn(path(t)) for t in ts]]).T          # (S, 1)
    dmax, k = C.interval_worst(dm)
    return bool(dmax[0] >= fail_mm), float(dmax[0]), ts[int(k[0])]


def chord_flags(path, hits_fn, fail_mm=10.0):
    """The chord rule for one vertex: both ends outside, two or more hits on the segment, chord >= fail_mm."""
    p0, p1 = path(0.0), path(1.0)
    hits = hits_fn(p0, p1)
    if len(hits) < 2:
        return False, 0.0
    ch = C.chord_mm(hits)
    return ch >= fail_mm, ch


class KnownAnswers(unittest.TestCase):
    def test_round_a_convex_body_chord_cuts_path_does_not(self):
        # a point on a circle of radius 70 mm round the sphere, from 60 degrees to -60 degrees through the far side
        def path(t):
            ang = np.deg2rad(-60 + 120 * t)
            return np.array([70 * np.cos(ang), 0.0, 70 * np.sin(ang)])
        ch_flag, ch = chord_flags(path, sphere_hits_m)
        self.assertTrue(ch_flag)                       # the straight chord cuts the sphere (about 71 mm)
        self.assertAlmostEqual(ch, 71.4, delta=0.5)
        for n in (2, 4, 8):
            flag, depth, _ = substep_flags(path, sphere_depth_mm, n)
            self.assertFalse(flag, n)                   # the real motion stays outside the sphere
            self.assertEqual(depth, 0.0)

    def test_fast_tunnelling_is_caught_by_both_rules(self):
        # a 9 cm plate (|x| <= 45 mm) crossed between two frames, from x = -100 to x = +100 mm
        def path(t):
            return np.array([-100 + 200 * t, 0.0, 0.0])
        ch_flag, ch = chord_flags(path, slab_hits_m)
        self.assertTrue(ch_flag)
        self.assertAlmostEqual(ch, 90.0, delta=0.01)
        for n in (2, 4, 8):
            flag, depth, t = substep_flags(path, slab_depth_mm, n)
            self.assertTrue(flag, n)
            self.assertAlmostEqual(depth, 45.0, delta=1e-6)   # the plate's centre at the sampled pose
            self.assertAlmostEqual(t, 0.5, delta=1e-9)

    def test_curved_entry_the_chord_misses_is_caught_by_substep(self):
        # from (-80, 0, 70) to (80, 0, 70) with a dip: at mid-interval the point is at (0, 0, -10), 40 mm inside
        def path(t):
            return np.array([-80 + 160 * t, 0.0, 70 - 320 * t * (1 - t)])
        ch_flag, ch = chord_flags(path, sphere_hits_m)
        self.assertFalse(ch_flag)                      # the chord is at z = 70, outside the sphere
        self.assertEqual(ch, 0.0)
        for n in (2, 4, 8):
            flag, depth, t = substep_flags(path, sphere_depth_mm, n)
            self.assertTrue(flag, n)
            self.assertAlmostEqual(depth, 40.0, delta=1e-6)
            self.assertAlmostEqual(t, 0.5, delta=1e-9)

    def test_narrow_dip_between_sub_poses_is_missed(self):
        # a dip of 40 mm centred at t = 0.3 (narrow: inside the sphere only for t in about 0.27 to 0.33): the interior
        # poses at N = 2 (t = 0.5) and N = 4 (t = 0.25, 0.5, 0.75) do not land in it
        def path(t):
            return np.array([-80 + 160 * t, 0.0, 70 - 80 * np.exp(-((t - 0.3) / 0.012) ** 2)])
        self.assertGreater(sphere_depth_mm(path(0.3)), 10.0)     # the real path does go in
        for n in (2, 4):
            flag, depth, _ = substep_flags(path, sphere_depth_mm, n)
            self.assertFalse(flag, n)
            self.assertEqual(depth, 0.0)
        flag, depth, _ = substep_flags(path, sphere_depth_mm, 10)  # a fine enough sampling finds it
        self.assertTrue(flag)

    def test_worst_pose_and_vertex_shapes(self):
        dm = np.array([[0.0, 12.0, 3.0], [20.0, 1.0, 3.0]])     # 2 poses, 3 vertices
        worst, k = C.interval_worst(dm)
        np.testing.assert_allclose(worst, [20.0, 12.0, 3.0])
        np.testing.assert_array_equal(k, [1, 0, 0])
        w0, k0 = C.interval_worst(np.zeros((3, 0)))
        self.assertEqual(w0.size, 0)
        self.assertEqual(k0.size, 0)

    def test_rule_names(self):
        self.assertEqual(C.DEFAULTS["tunnel"], "substep")     # "chord" stays selectable for old numbers
        self.assertEqual(set(C.TUNNEL_RULES), {"chord", "substep"})


if __name__ == "__main__":
    unittest.main()
