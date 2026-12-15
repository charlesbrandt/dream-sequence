"""The motion index: searching cards, and refusing ones that would mislead."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import motion_library  # noqa: E402
import motions  # noqa: E402
from dreamkit import motion_axes  # noqa: E402


def _example_cards():
    """The worked example's own cards: ``examples/`` in the public repo, ``open/`` beside the toolkit."""
    for base in (ROOT / "examples", ROOT.parent / "open"):
        folder = base / "james-and-the-biscuits" / "motions"
        if folder.is_dir():
            return motions.load(folder, "example")
    raise unittest.SkipTest("no example project here")


def _all():
    return motions.load() + _example_cards()


class Index(unittest.TestCase):
    def test_shipped_cards_pass_check(self):
        self.assertEqual(motions.check(_all(), Path("/nonexistent")), [])

    def test_a_project_folder_is_searched_with_the_toolkit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "c" / "p" / "motions").mkdir(parents=True)
            (root / "c" / "COLLECTION.yaml").write_text("name: c\nvisibility: open\n")
            (root / "c" / "p" / "state.yaml").write_text("phase: draft\n")
            card = (_example_cards()[0]["path"]).read_text()
            (root / "c" / "p" / "motions" / "mine.md").write_text(card)
            ids = [c["id"] for c in motions.load_all(root)]
            self.assertIn("mine", ids)
            self.assertIn("lib-cmu-mocap", ids)

    def test_action_outranks_a_mention(self):
        ids = [c["id"] for c in motions.search(_all(), ["walk"], skeleton="quadruped")]
        self.assertEqual(ids[0], "cat-walk")
        self.assertNotIn("lib-cmu-mocap", ids)

    def test_every_word_must_match(self):
        ids = [c["id"] for c in motions.search(_all(), ["cat", "biscuits"])]
        self.assertEqual(ids, ["cat-knead"])

    def test_notes_count_only_when_fields_do_not(self):
        cards = _all()
        self.assertNotIn("human-arrive-carrying", [c["id"] for c in motions.search(cards, ["walk"])])
        self.assertIn("cat-knead", [c["id"] for c in motions.search(cards, ["cushion"])])

    def test_private_path_and_bad_vocabulary_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "secret").mkdir()
            (root / "secret" / "COLLECTION.yaml").write_text("visibility: private\n")
            card = {"id": "x", "title": "x", "skeleton": ["dragon"], "action": ["fly"], "form": "mocap",
                    "status": "used", "license": "own", "where": ["secret/a.py"]}
            problems = " | ".join(motions.check([card], root))
        self.assertIn("dragon", problems)
        self.assertIn("private collection", problems)

    def test_versions_are_numbered_and_explained(self):
        card = {"id": "x", "title": "x", "skeleton": ["biped"], "action": ["dance"], "form": "mocap",
                "status": "wip", "license": "own", "where": ["a.bvh"]}
        good = [{"v": 1, "note": "raw"}, {"v": 2, "note": "feet"}]
        self.assertEqual(motions.check([{**card, "versions": good}], Path("/nonexistent")), [])
        for bad in ([{"v": 2, "note": "raw"}], [{"v": 1}], "v2"):
            problems = motions.check([{**card, "versions": bad}], Path("/nonexistent"))
            self.assertIn("versions must be", " ".join(problems))


def clip(source, path, description):
    return {"source": source, "path": path, "description": description}


class Axes(unittest.TestCase):
    drunk = clip("100style", "100style/100STYLE/Drunk/Drunk_BW.bvh", "drunk - walk backward")
    sad = clip("100style", "100style/100STYLE/Depressed/Depressed_FW.bvh", "depressed - walk forward")
    proud = clip("100style", "100style/100STYLE/Proud/Proud_FW.bvh", "proud - walk forward")
    plain = clip("cmu", "cmu/data/002/02_01.bvh", "walk")
    sitting = clip("cmu", "cmu/data/013/13_01.bvh", "sit on stool  [walk, run, everyday]")
    box = clip("accad", "accad/x/Male2_B19_WalkToPickUpBox.bvh", "male2 b19 walk to pick up box")

    def find(self, *words, **forced):
        rows = [self.drunk, self.sad, self.proud, self.plain, self.sitting, self.box]
        return [r for r, _, _ in motion_library.search(rows, motion_axes.parse(words, **forced))]

    def test_each_source_maps_onto_the_same_axes(self):
        f = motion_axes.clip_facets(self.drunk)
        self.assertEqual((f.stated["action"], f.stated["direction"]), ({"walk"}, {"backward"}))
        self.assertIn("drunk", f.stated["manner"])
        f = motion_axes.clip_facets(self.box)
        self.assertEqual(f.performer, "accad-male2")
        self.assertTrue({"walk", "pick-up"} <= f.inferred["action"])
        self.assertEqual((f.inferred["interaction"], f.inferred["phase"]), ({"box"}, {"transition"}))
        self.assertEqual(motion_axes.clip_facets(self.plain).performer, "cmu-02")

    def test_a_different_value_excludes_and_a_missing_one_does_not(self):
        found = self.find("tired", "walk")
        self.assertIn(self.sad, found)
        self.assertIn(self.plain, found)
        self.assertNotIn(self.proud, found)
        self.assertLess(found.index(self.sad), found.index(self.plain))

    def test_missing_alone_is_not_a_match(self):
        self.assertNotIn(self.plain, self.find("tired"))

    def test_session_description_ranks_below_the_take(self):
        found = self.find("walk")
        self.assertEqual(found[-1], self.sitting)

    def test_flags_and_phrases(self):
        self.assertEqual(self.find(action="pick-up", interaction="box"), [self.box])
        self.assertEqual(self.find("pick", "up", "box"), [self.box])
        self.assertEqual(self.find("walk", manner="drunk", direction="backward")[0], self.drunk)

    def test_unknown_words_still_search_as_text(self):
        self.assertEqual(self.find("depressed"), [self.sad])
        self.assertEqual(self.find("xylophone"), [])

    def test_cards_share_the_vocabulary(self):
        ids = [c["id"] for c in motions.search(_all(), ["goodbye", "waving"])]
        self.assertIn("human-wave-goodbye", ids)


if __name__ == "__main__":
    unittest.main()
