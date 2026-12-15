"""``motion:`` replaces the scene description for video engines only."""

import sys
import unittest
from argparse import Namespace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import compile as compiler  # noqa: E402
from dreamkit import adapters, frames  # noqa: E402

CONFIG = {"aesthetic": ["ink and watercolor", "cramped flat"]}
ARGS = Namespace(width=None, height=None, seed_offset=0, steps=None, cfg=None,
                 length=None, fps=None, first_frame="start.png", last_frame="")


def positive(model, front):
    scene = frames.Scene(slug="01-x", path=Path("frames/01-x.md"), index=0,
                         front=front, body="A cat sits on a sofa.")
    workflow, _, _ = compiler.compile_scene(CONFIG, scene, adapters.get(model), ARGS)
    return str(workflow)


class MotionPrompt(unittest.TestCase):
    def test_video_uses_motion_instead_of_prose(self):
        text = positive("wan22_ti2v_5b", {"motion": "The tail\nsways once."})
        self.assertIn("ink and watercolor. The tail sways once", text)
        self.assertNotIn("sits on a sofa", text)
        self.assertNotIn("cramped flat", text)

    def test_stills_ignore_motion(self):
        text = positive("flux1krea", {"motion": "The tail sways once."})
        self.assertIn("sits on a sofa", text)
        self.assertNotIn("sways", text)

    def test_video_without_motion_keeps_prose(self):
        self.assertIn("sits on a sofa", positive("wan22_ti2v_5b", {}))


if __name__ == "__main__":
    unittest.main()
