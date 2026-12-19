import os
import tempfile
import unittest
from pathlib import Path

from dreamkit import config


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self._saved = dict(os.environ)
        for k in ("DREAMS_COMFYUI_URL", "DREAMS_SSH_HOST", "DREAMS_MODELS_DIR", "DREAMS_CONFIG"):
            os.environ.pop(k, None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved)

    def test_defaults_name_no_host(self):
        os.environ["DREAMS_CONFIG"] = "/nonexistent/config.yaml"
        self.assertEqual(config.get("comfyui_url"), "http://127.0.0.1:8188")
        self.assertEqual(config.get("ssh_host"), "")

    def test_file_then_env_wins(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "c.yaml"
            f.write_text("comfyui_url: http://box:8188\nssh_host: box\n")
            os.environ["DREAMS_CONFIG"] = str(f)
            self.assertEqual(config.get("ssh_host"), "box")
            os.environ["DREAMS_SSH_HOST"] = ""
            self.assertEqual(config.get("ssh_host"), "")
            os.environ["DREAMS_COMFYUI_URL"] = "http://other:1"
            self.assertEqual(config.get("comfyui_url"), "http://other:1")


if __name__ == "__main__":
    unittest.main()
