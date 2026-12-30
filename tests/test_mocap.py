"""The parts of the video-to-motion pipeline that need no GPU and no Blender."""

import copy
import hashlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/dream-sequence/scripts/motion-capture"))

try:
    import numpy as np
    import score
except ImportError:  # numpy is only needed for scoring
    np = None
import capture  # noqa: E402
import mocap  # noqa: E402
import split  # noqa: E402


def png(pixels, filter_kind=0):
    """An 8-bit RGB PNG of the given grey rows, using one row filter."""
    rows = [bytes(v for p in row for v in (p, p, p)) for row in pixels]
    raw, prev = b"", bytes(len(rows[0]))
    for row in rows:
        if filter_kind == 2:  # up
            raw += b"\x02" + bytes((x - y) & 255 for x, y in zip(row, prev))
        elif filter_kind == 1:  # sub
            raw += b"\x01" + bytes((x - (row[i - 3] if i >= 3 else 0)) & 255 for i, x in enumerate(row))
        else:
            raw += b"\x00" + row
        prev = row

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    head = struct.pack(">IIBBBBB", len(pixels[0]), len(pixels), 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


class Masks(unittest.TestCase):
    def test_empty_and_filled(self):
        black = [[0] * 8 for _ in range(6)]
        dot = copy.deepcopy(black)
        dot[5][7] = 255
        for kind in (0, 1, 2):
            self.assertFalse(capture.png_has_white(png(black, kind)))
            self.assertTrue(capture.png_has_white(png(dot, kind)))


class Camera(unittest.TestCase):
    def test_fov_follows_the_long_side(self):
        self.assertAlmostEqual(mocap.vertical_fov(1080, 1920), 69.0)
        self.assertAlmostEqual(mocap.vertical_fov(1920, 1080), 42.3, delta=.3)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
    def test_size_follows_the_rotation_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            flat, turned = Path(tmp) / "flat.mp4", Path(tmp) / "turned.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=64x36:duration=0.1",
                            "-pix_fmt", "yuv420p", flat], check=True)
            self.assertEqual(mocap.probe(flat), (64, 36))
            for angle, size in ((90, (36, 64)), (-90, (36, 64)), (180, (64, 36))):
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", str(angle), "-i", flat,
                                "-c", "copy", turned], check=True)
                self.assertEqual(mocap.probe(turned), size, angle)


class Shots(unittest.TestCase):
    def test_short_shots_are_skipped_and_long_ones_divided(self):
        self.assertEqual(split.shots([4.0, 5.0], 25.0, 2.0, 10.0), [(0.0, 4.0), (5.0, 15.0), (15.0, 25.0)])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
    def test_a_cut_is_found_and_no_frame_crosses_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "two.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:size=64x36:rate=30:d=1",
                            "-f", "lavfi", "-i", "color=white:size=64x36:rate=30:d=1.5",
                            "-filter_complex", "concat=n=2", "-pix_fmt", "yuv420p", video], check=True)
            cuts = split.detect(video, 0.3)
            self.assertEqual(len(cuts), 1)
            duration, fps = split.info(video)
            for i, ((start, end), frames) in enumerate(zip(split.shots(cuts, duration, 0.5), (30, 45))):
                part = Path(tmp) / f"{i}.mp4"
                split.export(video, part, start, end, fps)
                count = subprocess.check_output(
                    ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                     "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", part], text=True)
                self.assertEqual(int(count.strip().rstrip(",")), frames)


@unittest.skipIf(np is None, "numpy not installed")
class Scoring(unittest.TestCase):
    def people(self):
        rng = np.random.default_rng(0)
        out = []
        for i, x in enumerate((-1.0, 1.0)):
            base = {k: rng.normal(scale=.4, size=3) for k in score.BVH}
            joints = {k: np.tile(v + [x, 5, 1], (40, 1)) for k, v in base.items()}
            out.append({"name": f"p{i}", "present": np.ones(40, bool), "joints": joints})
        return out

    def test_truth_against_itself_is_clean_in_any_order(self):
        truth = self.people()
        report = score.score(copy.deepcopy(truth)[::-1], truth)
        self.assertEqual(score.failures(report), [])
        self.assertLess(report["limb_direction_deg_median"], .1)
        self.assertEqual(report["spacing_error_cm_median"], 0)

    def test_swapped_identities_are_caught(self):
        truth = self.people()
        got = copy.deepcopy(truth)
        for k in score.BVH:  # exchange the two for the last quarter
            a, b = got[0]["joints"][k][30:].copy(), got[1]["joints"][k][30:].copy()
            got[0]["joints"][k][30:], got[1]["joints"][k][30:] = b, a
        report = score.score(got, truth)
        self.assertGreater(report["identity_swap_frames_pct"], 20)

    def test_missing_person_fails(self):
        truth = self.people()
        report = score.score(copy.deepcopy(truth)[:1], truth)
        self.assertEqual(report["people_missing"], 1)
        self.assertTrue(score.failures(report))


class Hands(unittest.TestCase):
    def ident(self, hands, finished=None):
        return mocap.identify(hashlib.sha256(b"video"), 4, 69.0, hands, finished)

    def test_fingers_are_captured_unless_refused(self):
        self.assertIn("--hands", self.ident(None)[0])
        self.assertNotIn("--hands", self.ident(False)[0])

    def test_a_rerun_reuses_a_finger_less_capture_unless_asked(self):
        old = self.ident(False)[1]
        self.assertEqual(self.ident(None, old)[1], old)
        self.assertNotEqual(self.ident(True, old)[1], old)


if __name__ == "__main__":
    unittest.main()
