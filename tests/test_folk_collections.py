"""A project may draw on more than one folk collection (folkref.py).

folk is replaced by patching the single function that calls it.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dreamkit import folkref  # noqa: E402

AGENT = {"mint": "agent", "define": "agent", "depict": "agent"}
CLOSED = {"mint": "human", "define": "human", "depict": "none"}


def _entry(description="a bird", delegation=AGENT):
    return {"kind": "person", "description": description, "delegation": delegation}


class TestFolkCollections(unittest.TestCase):

    def setUp(self):
        folkref.clear_cache()
        self.addCleanup(folkref.clear_cache)

    def _resolve(self, entries, collections):
        def render(ref, prefix, collection, checkpoint):
            value = entries.get(collection)
            if value is None:
                raise folkref._NotInCollection(f"{ref} not found")
            if isinstance(value, Exception):
                raise value
            return value

        with mock.patch.object(folkref, "_render", side_effect=render):
            return folkref.resolve("person:a", collection=collections)

    def test_config_accepts_a_name_or_a_list(self):
        pick = folkref.folk_collection_for
        self.assertEqual(pick("personal", {}), "dreams-personal")
        self.assertEqual(pick("personal", {"folk_collection": []}), "dreams-personal")
        self.assertEqual(pick("personal", {"folk_collection": "birds"}), "birds")
        self.assertEqual(pick("personal", {"folk_collection": ["birds"]}), "birds")
        self.assertEqual(pick("personal", {"folk_collection": ["birds", "characters"]}),
                         ["birds", "characters"])

    def test_found_in_any_listed_collection(self):
        self.assertEqual(self._resolve({"two": _entry()}, ["one", "two"]), _entry())

    def test_found_nowhere(self):
        with self.assertRaisesRegex(RuntimeError, "did not resolve in any of: one, two"):
            self._resolve({}, ["one", "two"])

    def test_two_different_entities_under_one_slug_is_an_error(self):
        entries = {"one": _entry("a bird"), "two": _entry("a man")}
        with self.assertRaisesRegex(RuntimeError, "different entities"):
            self._resolve(entries, ["one", "two"])

    def test_a_linked_entity_takes_the_lower_delegation_in_either_order(self):
        entries = {"one": _entry(), "two": _entry(delegation=CLOSED)}
        for order in (["one", "two"], ["two", "one"]):
            folkref.clear_cache()
            self.assertEqual(self._resolve(entries, order)["delegation"],
                             {"mint": "human", "define": "human", "depict": "none"})

    def test_missing_delegation_counts_as_human(self):
        bare = {"kind": "person", "description": "a bird"}
        got = self._resolve({"one": _entry(), "two": bare}, ["one", "two"])
        self.assertEqual(got["delegation"]["depict"], "human")

    def test_a_broken_collection_is_not_skipped(self):
        entries = {"one": _entry(), "two": RuntimeError("unreadable")}
        with self.assertRaisesRegex(RuntimeError, "unreadable"):
            self._resolve(entries, ["one", "two"])


if __name__ == "__main__":
    unittest.main()
