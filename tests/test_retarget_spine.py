"""Every way of putting a capture on an MPFB body keeps the body's own spine shape. Made-up skeletons, no footage.

Needs Blender with the MPFB extension; skipped without them.
"""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path

HELPER = Path(__file__).with_name("blender_retarget_spine.py")
TOOLS = ("sidebyside", "retarget", "apply_bvh", "synth", "sidebyside-cmu")


class Spine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("blender"):
            raise unittest.SkipTest("blender not installed")
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run(["blender", "--background", "--python-exit-code", "1", "--python", str(HELPER),
                                  "--", tmp], capture_output=True, text=True, timeout=600)
        if "No module named 'bl_ext.blender_org.mpfb" in run.stdout + run.stderr:
            raise unittest.SkipTest("MPFB extension not installed")
        if run.returncode:
            raise AssertionError((run.stdout + run.stderr)[-3000:])
        found = [json.loads(line[6:]) for line in run.stdout.splitlines() if line.startswith("SPINE ")]
        cls.results = {r["tool"]: r for r in found}

    def test_upright_source_leaves_the_body_as_it_rests(self):
        for tool in TOOLS:
            with self.subTest(tool):
                r = self.results[tool]
                for rest, posed in zip(r["rest"], r["straight"]):
                    self.assertAlmostEqual(posed, rest, delta=1.5)

    def test_a_bend_arrives_as_the_same_bend(self):
        for tool in TOOLS:
            with self.subTest(tool):
                r = self.results[tool]
                turned = [b - a for a, b in zip(r["straight"], r["bent"])]
                # pelvis and lower spine stay; everything from Spine2 up leans 20 degrees more
                for got, want in zip(turned, (0, 0, 20, 20, 20)):
                    self.assertAlmostEqual(got, want, delta=1.5)


if __name__ == "__main__":
    unittest.main()
