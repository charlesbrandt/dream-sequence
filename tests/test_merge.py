"""merge.py on synthetic clips: no GPU, Blender or footage."""
import contextlib, io, json, sys, tempfile, unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/dream-sequence/scripts/motion-capture"))
import merge  # noqa: E402

HEAD = """HIERARCHY
ROOT body_world
{
 OFFSET 0 0 0
 CHANNELS 6 Xposition Yposition Zposition Xrotation Yrotation Zrotation
 JOINT Hips
 {
  OFFSET 0 0 90
  CHANNELS 3 Xrotation Yrotation Zrotation
  End Site
  {
   OFFSET 0 0 10
  }
 }
}
"""


def motion(frames: range, x0: float = 0.0) -> np.ndarray:
    t = np.array(frames, float)
    d = np.zeros((len(t), 9))
    d[:, 0], d[:, 1], d[:, 5], d[:, 6] = x0 + t, 200, t * 2, 20 * np.sin(t / 10)
    return d


def piece(root: Path, name: str, people: list, pitch: float = 0.0) -> Path:
    folder = root / name
    folder.mkdir()
    report = []
    for i, data in enumerate(people, 1):
        rows = "\n".join(" ".join(f"{v:.6f}" for v in r) for r in data)
        (folder / f"person-{i:02d}.bvh").write_text(
            f"{HEAD}MOTION\nFrames: {len(data)}\nFrame Time: 0.033333\n{rows}\n")
        report.append({"name": f"person-{i:02d}", "present": [[0, len(data) - 1]]})
    (folder / "motions.json").write_text(json.dumps(
        {"frames": len(people[0]), "camera_pitch_deg": pitch, "people": report, "warnings": []}))
    return folder


class Merge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def run_merge(self, *pieces):
        with contextlib.redirect_stdout(io.StringIO()):
            merge.merge(list(pieces), self.root / "out", {})
        return json.loads((self.root / "out/motions.json").read_text())

    def read(self, n):
        return merge.read_bvh(self.root / f"out/person-{n:02d}.bvh")[1]

    def test_cut_clip_comes_back_and_numbering_swaps_are_followed(self):
        a = piece(self.root, "a", [motion(range(40)), motion(range(40), 500)])
        b = piece(self.root, "b", [motion(range(40, 80), 500), motion(range(40, 80))])
        self.assertEqual(len(self.run_merge(a, b)["people"]), 2)
        np.testing.assert_allclose(self.read(1), motion(range(80)), atol=1e-2)
        np.testing.assert_allclose(self.read(2), motion(range(80), 500), atol=1e-2)

    def test_step_at_the_join_is_spread(self):
        a = piece(self.root, "a", [motion(range(40))])
        b = piece(self.root, "b", [motion(range(40, 80), 30)])
        self.run_merge(a, b)
        self.assertLess(np.abs(np.diff(self.read(1)[:, 0])).max(), 4)  # was 31 cm in one frame

    def test_far_apart_is_someone_else(self):
        a = piece(self.root, "a", [motion(range(40))])
        b = piece(self.root, "b", [motion(range(40, 80), 300)])
        self.assertEqual(len(self.run_merge(a, b)["people"]), 2)

    def test_different_tilts_are_refused(self):
        a = piece(self.root, "a", [motion(range(40))], 9.75)
        b = piece(self.root, "b", [motion(range(40, 80))], 13)
        with self.assertRaises(SystemExit):
            self.run_merge(a, b)

    def test_one_person_split_into_two_tracks(self):
        a = piece(self.root, "a", [motion(range(100)), motion(range(100)), motion(range(100), 900)])
        meta = json.loads((a / "motions.json").read_text())
        for p, present in zip(meta["people"], ([[0, 69]], [[70, 99]], [[5, 20]])):
            p["present"] = present
        meta["people"][1]["present"] = [[35, 99]]
        (a / "motions.json").write_text(json.dumps(meta))
        with contextlib.redirect_stdout(io.StringIO()):
            merge.merge([a], self.root / "out", {}, True)
        out = json.loads((self.root / "out/motions.json").read_text())
        self.assertEqual([p["present"] for p in out["people"]], [[[0, 99]]])
        np.testing.assert_allclose(self.read(1), motion(range(100)), atol=1e-2)

    def test_one_person_ignores_a_stand_in_that_teleports(self):
        noise = motion(range(100), 30)
        noise[80:, 0] += 400
        a = piece(self.root, "a", [motion(range(100)), noise])
        meta = json.loads((a / "motions.json").read_text())
        meta["people"][0]["present"] = [[0, 69]]
        meta["people"][1]["present"] = [[35, 99]]
        (a / "motions.json").write_text(json.dumps(meta))
        with contextlib.redirect_stdout(io.StringIO()):
            merge.merge([a], self.root / "out", {}, True)
        out = json.loads((self.root / "out/motions.json").read_text())
        self.assertEqual(out["people"][0]["present"], [[0, 69]])
        np.testing.assert_allclose(self.read(1), motion(range(100)), atol=1e-2)  # none of the stand-in

    def test_one_person_far_join_is_not_blended(self):
        a = piece(self.root, "a", [motion(range(40))])
        b = piece(self.root, "b", [motion(range(40, 80), 500)])
        with contextlib.redirect_stdout(io.StringIO()):
            merge.merge([a, b], self.root / "out", {}, True)
        np.testing.assert_allclose(self.read(1), np.concatenate([motion(range(40)), motion(range(40, 80), 500)]),
                                   atol=1e-2)
        self.assertIn("not blended", json.loads((self.root / "out/motions.json").read_text())["warnings"][0])

    def test_split_at_a_cut(self):
        a = piece(self.root, "a", [motion(range(60))])
        with contextlib.redirect_stdout(io.StringIO()):
            merge.merge([a], self.root / "out", {}, splits=[merge.seconds("0:01")])
        parts = [merge.read_bvh(self.root / f"out/person-01-part{n}.bvh")[1] for n in (1, 2)]
        self.assertEqual([len(p) for p in parts], [30, 30])
        np.testing.assert_allclose(np.concatenate(parts), motion(range(60)), atol=1e-3)

    def test_euler_round_trip(self):
        angles = np.random.default_rng(0).uniform(-80, 80, (20, 3))
        for order in ([0, 1, 2], [2, 0, 1], [2, 1, 0]):
            r = np.tile(np.eye(3), (20, 1, 1))
            for k, axis in enumerate(order):
                r = r @ merge.axis_matrix(axis, angles[:, k])
            np.testing.assert_allclose(merge.to_euler(r, order), angles, atol=1e-6)


if __name__ == "__main__":
    unittest.main()
