"""Git state and gate reading against a real throwaway repo."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dreamkit import gitstate, yamlio  # noqa: E402


class TestGateReading(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_all_digit_commit_id_survives_yaml(self):
        state = self.tmp / "state.yaml"
        state.write_text("gate:\n  approved_commit: 0423163\n", encoding="utf-8")
        self.assertEqual(yamlio.scalar_text(state, "gate", "approved_commit"), "0423163")
        self.assertIsNone(yamlio.scalar_text(state, "gate", "missing"))

    def test_first_render_ledger_is_machine_written(self):
        subprocess.run(["git", "init", "-q", str(self.tmp)], check=True)
        renders = self.tmp / "a-project" / "renders"
        renders.mkdir(parents=True)
        (renders / "manifest.jsonl").write_text("{}\n", encoding="utf-8")
        (self.tmp / "a-project" / "README.md").write_text("x\n", encoding="utf-8")
        st = gitstate.read(self.tmp)
        self.assertEqual(st.dirty_machine, ["a-project/renders/manifest.jsonl"])
        self.assertEqual(st.dirty_human, ["a-project/README.md"])


if __name__ == "__main__":
    unittest.main()
