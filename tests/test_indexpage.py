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

    def test_lessons_about_and_passages(self):
        (self.project / "lessons.md").write_text("# Lessons\n\nLead.\n\n- *One* <thing>\n- Two\n")
        (self.project / "about.md").write_text("## Author\n\nSomeone.\n")
        (self.project / "source").mkdir()
        (self.project / "source" / "t.txt").write_text("skip\nfirst <line>\nsecond\nskip too\n")
        (self.project.parent / "outside.txt").write_text("secret\n")
        (self.project / "passages.yaml").write_text(
            "source: source/t.txt\ntale: [2, 3]\nframes:\n  01-a: [[2, 2], [3, 3]]\n"
            "  02-b: {source: ../outside.txt, lines: [1, 1]}\n")
        page = indexpage.build(self.project).read_text()
        self.assertIn("<ul><li><em>One</em> &lt;thing&gt;</li><li>Two</li></ul>", page)
        self.assertIn("<h3>Author</h3><p>Someone.</p>", page)
        self.assertIn('<div class="text">first &lt;line&gt;\nsecond</div>', page)
        self.assertIn("lines 2–2, 3–3", page)
        self.assertNotIn("skip", page)
        self.assertNotIn("secret", page)

    def test_outline_replaces_whole_text_and_per_frame_passages(self):
        (self.project / "source").mkdir()
        (self.project / "source" / "t.txt").write_text("skip\nfirst\nsecond\n")
        (self.project / "passages.yaml").write_text(
            "source: source/t.txt\ntale: [2, 3]\nframes:\n  01-a: [2, 2]\n")
        (self.project / "outline.md").write_text(
            "# T\n\nsource: source/t.txt\n\n## Part\n\nPart gist.\n\n### Scene <one>\n\n"
            "Scene gist.\n\nlines: 3-3\nframes: 01-a\n\nThe retelling.\n")
        page = indexpage.build(self.project).read_text()
        self.assertIn('<span class="gist">Part gist.</span>', page)
        self.assertIn("Scene &lt;one&gt;", page)
        self.assertIn("<p>The retelling.</p>", page)
        self.assertIn('<div class="text">second</div>', page)
        self.assertNotIn("Read the whole story", page)
        self.assertNotIn("Read this part", page)

    def test_outline_names_carry_the_whos_who_entry(self):
        (self.project / "about.md").write_text(
            "## Who's who\n\n- **The reed**, a \"helper\". <!-- also: Reeds -->\n\n## Other\n\n- **Gist**\n")
        (self.project / "outline.md").write_text(
            "## Part\n\nGist: the reed, the reed, breed.\n\n### S\n\nReeds speak.\n")
        page = indexpage.build(self.project).read_text()
        self.assertEqual(page.count('class="who"'), 2)
        self.assertIn('data-who="The reed, a &quot;helper&quot;.">reed</span>, the reed, breed', page)
        self.assertNotIn("also:", page)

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
