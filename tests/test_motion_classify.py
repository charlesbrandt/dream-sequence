"""Measuring a clip: synthetic walks, runs and dances with known answers."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    import numpy as np

    from dreamkit import motion_measure as mm
except ImportError:
    np = None

FPS, THIGH, SHIN, HIP_HEIGHT = 60, 45.0, 45.0, 92.0


def clip(hip_path, stance=0.6, period=1.0, up="y"):
    """BVH text for a body facing +forward whose hips follow hip_path (frames, 2: left, forward).

    Each foot stands still for `stance` of a cycle, then swings to catch up, the two
    half a cycle apart. Below 0.5 there are moments with neither foot down.
    """
    n = len(hip_path)
    t = np.arange(n) / FPS

    def at(times):
        return np.stack([np.interp(times, t, hip_path[:, k]) for k in (0, 1)], 1)

    feet = []
    for offset in (0.0, 0.5):
        cycle = t / period + offset
        base, phase = np.floor(cycle), cycle % 1
        swing = np.clip((phase - stance) / (1 - stance), 0, 1)[:, None]
        a = at((base - offset) * period)
        b = at((base + 1 - offset) * period)
        feet.append(a + (b - a) * swing)

    def xyz(left, height, forward):
        # y-up faces +z with left = +x; z-up faces -y with left = +x
        return (left, height, forward) if up == "y" else (left, -forward, height)

    def fmt(v):
        return " ".join(f"{x:.4f}" for x in v)

    def leg(side, sign):
        return f"""JOINT {side}UpLeg {{ OFFSET {fmt(xyz(10 * sign, 0, 0))} CHANNELS 0
          JOINT {side}Leg {{ OFFSET {fmt(xyz(0, -THIGH, 0))} CHANNELS 0
            JOINT {side}Foot {{ OFFSET {fmt(xyz(0, -SHIN, 0))}
              CHANNELS 3 Xposition Yposition Zposition
              End Site {{ OFFSET 0 0 0 }} }} }} }}"""

    head = (f"HIERARCHY ROOT Hips {{ OFFSET 0 0 0 CHANNELS 3 Xposition Yposition Zposition\n"
            f"{leg('Left', 1)}\n{leg('Right', -1)} }}\nMOTION\nFrames: {n}\nFrame Time: {1 / FPS}\n")
    rows = []
    for i in range(n):
        left, forward = hip_path[i]
        row = list(xyz(left, HIP_HEIGHT, forward))
        for foot in feet:
            d = foot[i] - hip_path[i]
            # position channels replace the offset: this is the foot relative to its knee
            row += xyz(d[0], -SHIN, d[1])
        rows.append(fmt(row))
    return head + "\n".join(rows) + "\n"


def straight(left=0.0, forward=0.0, seconds=8):
    t = np.arange(seconds * FPS) / FPS
    return np.stack([t * left, t * forward], 1)


@unittest.skipIf(np is None, "needs numpy")
class Measure(unittest.TestCase):
    def measure(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.bvh"
            path.write_text(text)
            return mm.measure(path)

    def test_idle(self):
        m = self.measure(clip(straight()))
        self.assertEqual((m.action, m.direction), ("idle", ""))

    def test_walk_each_way(self):
        for name, path in (("forward", straight(forward=90)), ("backward", straight(forward=-90)),
                           ("sideways", straight(left=90))):
            with self.subTest(name):
                m = self.measure(clip(path))
                self.assertEqual((m.action, m.direction), ("walk", name))

    def test_contact_decides_walk_or_run_not_speed(self):
        same_speed = straight(forward=130)
        self.assertEqual(self.measure(clip(same_speed, stance=0.65)).action, "walk")
        self.assertEqual(self.measure(clip(same_speed, stance=0.28, period=0.7)).action, "run")

    def test_wandering_every_which_way_is_not_locomotion(self):
        t = np.arange(12 * FPS) / FPS
        circle = np.stack([60 * np.cos(2 * t), 60 * np.sin(2 * t)], 1)  # the body never turns with it
        m = self.measure(clip(circle))
        self.assertEqual((m.action, m.direction), ("", ""))
        self.assertIn("changing direction", m.why)

    def test_start_and_stop(self):
        still, go = np.zeros((3 * FPS, 2)), straight(forward=90, seconds=4)
        start = np.concatenate([still, go])
        stop = np.concatenate([go, np.tile(go[-1], (3 * FPS, 1))])
        self.assertEqual(self.measure(clip(start)).phase, "start")
        self.assertEqual(self.measure(clip(stop)).phase, "stop")

    def test_z_up(self):
        m = self.measure(clip(straight(forward=90), up="z"))
        self.assertEqual((m.action, m.direction), ("walk", "forward"))

    def test_position_channels_replace_the_offset(self):
        # Blender writes child positions absolute. Adding the offset doubled our own captures' legs.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.bvh"
            path.write_text(clip(straight()))
            joints, data, _ = mm.read_bvh(path)
            knee, foot = mm.positions(joints, data, ["LeftLeg", "LeftFoot"])
        self.assertAlmostEqual(float(np.linalg.norm(foot[0] - knee[0])), SHIN, places=2)

    def test_unknown_skeleton_says_so(self):
        with self.assertRaisesRegex(ValueError, "unknown skeleton"):
            self.measure(clip(straight()).replace("LeftUpLeg", "bone7"))


if __name__ == "__main__":
    unittest.main()
