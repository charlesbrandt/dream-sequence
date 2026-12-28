import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "check_hygiene.py"


class CommitsTest(unittest.TestCase):
    def test_finds_what_history_would_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ | {"DREAMS_HYGIENE_LOCAL": os.devnull, "GIT_CONFIG_GLOBAL": os.devnull,
                                "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com",
                                "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.com"}

            def git(*args):
                subprocess.run(["git", *args], cwd=tmp, env=env, check=True, capture_output=True)

            def commit(text, message):
                Path(tmp, "f.md").write_text(text)
                git("add", "f.md")
                git("commit", "-qm", message)

            def check():
                return subprocess.run([sys.executable, str(SCRIPT), "--commits", "base..HEAD"], cwd=tmp, env=env,
                                      capture_output=True, text=True)

            git("init", "-q")
            commit("start\n", "start")
            git("tag", "base")
            commit("fine\n", "fine")
            self.assertEqual(check().returncode, 0)
            address = ".".join(["192", "168", "0", "9"])   # built here so this file passes the check
            commit(f"host {address}\n", "add host")
            commit("fine again\n", "remove host. Local " + "only")
            result = check()
            self.assertEqual(result.returncode, 1)
            self.assertIn("private address", result.stdout)     # gone from the files, still in history
            self.assertIn("held back", result.stdout)


if __name__ == "__main__":
    unittest.main()
