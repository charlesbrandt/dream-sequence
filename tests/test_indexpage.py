import json
import tempfile
import unittest
from pathlib import Path

from dreamkit import indexpage


class IndexPageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name) / "collection" / "story"
        (self.project / "frames").mkdir(parents=True)
        (self.project / "renders" / "01-a").mkdir(parents=True)
        (self.project / "frames" / "01-a.md").write_text("---\nseed: 1\n---\n\n# 01\n\nA <red> door.\n")
        (self.project / "frames" / "02-b.md").write_text("Nothing yet.\n")

    def _rows(self, *rows):
        (self.project / "renders" / "manifest.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows))

    def _row(self, name, ts):
        return {"slug": "01-a", "status": "complete", "kind": "image", "model": "m",
                "ts": ts, "path": f"renders/01-a/{name}"}

    def test_takes_newest_first_missing_and_unrendered(self):
        (self.project / "renders" / "01-a" / "old.png").write_bytes(b"x")
        old = self._row("old.png", "2026-01-01T00:00:00+00:00")
        self._rows(old, old, self._row("gone.png", "2026-02-01T00:00:00+00:00"))
        page = indexpage.build(self.project).read_text()
        self.assertEqual(page.count('src="01-a/old.png"'), 1)
        self.assertLess(page.index("not on this host"), page.index('src="01-a/old.png"'))
        self.assertIn("A &lt;red&gt; door.", page)
        self.assertIn("not rendered yet", page)

    def test_no_manifest_yet(self):
        self.assertIn("0 takes", indexpage.build(self.project).read_text())

    def test_workspace_lists_open_projects_with_summary(self):
        root = self.project.parent.parent
        collection = self.project.parent
        (collection / "COLLECTION.yaml").write_text("visibility: open\n")
        (self.project / "summary.md").write_text("A door <opens>.\n")
        (self.project / "renders" / "01-a" / "a.png").write_bytes(b"x")
        self._rows(self._row("a.png", "2026-01-01T00:00:00+00:00"))
        self.assertIn("A door &lt;opens&gt;.", indexpage.build(self.project).read_text())
        self.assertIn("story/renders/index.html", indexpage.build_workspace(root).read_text())
        (collection / "COLLECTION.yaml").write_text("visibility: private\n")
        self.assertNotIn("story", indexpage.build_workspace(root).read_text())


if __name__ == "__main__":
    unittest.main()
