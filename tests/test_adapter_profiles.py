"""Every adapter's profile must exist in model_profiles.yaml.

An empty profile silently disables preflight's memory-requirement and
model-file checks for that model when render.py runs them inline (it resolves
the profile through the adapter). Run from the toolkit root:
``python3 -m unittest discover -s tests``.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import preflight  # noqa: E402
from dreamkit import adapters  # noqa: E402


class AdapterProfiles(unittest.TestCase):
    def test_every_adapter_names_a_declared_profile(self):
        profiles = preflight.load_profiles(ROOT / "model_profiles.yaml")
        for name in adapters.names():
            key = adapters.get(name).profile
            with self.subTest(adapter=name):
                self.assertTrue(key, f"{name} has no profile")
                self.assertIn(key, profiles)
                self.assertTrue(profiles[key].get("requires_gb"),
                                f"{key} declares no requires_gb")


if __name__ == "__main__":
    unittest.main()
