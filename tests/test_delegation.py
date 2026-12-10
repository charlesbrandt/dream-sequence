"""Per-project delegation capped by folk (docs/design/per-project-delegation.md).

The folk side is injected (``resolver=``), so these run without folk installed.
Run from the toolkit root: ``python3 -m unittest discover -s tests``.
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import preflight  # noqa: E402
from dreamkit import delegation, project  # noqa: E402


def _folk(levels_by_ref, missing=()):
    """A fake folkref.resolve: ref -> {"delegation": {...}}."""
    calls = []

    def resolver(ref, collection=None):
        calls.append((ref, collection))
        if ref in missing:
            raise RuntimeError(f"folk: {ref} did not resolve")
        levels = levels_by_ref.get(ref)
        data = {"kind": ref.split(":")[0], "description": "x"}
        if levels is not None:
            data["delegation"] = levels
        return data

    resolver.calls = calls
    return resolver


AGENT = {"mint": "human", "define": "agent", "depict": "agent"}
HUMAN = {"mint": "human", "define": "human", "depict": "human"}
NONE = {"mint": "human", "define": "human", "depict": "none"}


class _ProjectCase(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.proj = self.tmp / "a-project"
        (self.proj / "frames").mkdir(parents=True)

    def _frame(self, name, front):
        (self.proj / "frames" / f"{name}.md").write_text(f"---\n{front}\n---\nbody\n", encoding="utf-8")

    def _resolve(self, state, resolver, policy=None, config=None):
        return delegation.resolve(self.proj, "personal", state, policy or {},
                                  config=config if config is not None else {}, resolver=resolver)


class TestRequest(unittest.TestCase):

    def test_absent_is_human(self):
        self.assertEqual(delegation.request(None)[0], {"gate": "human", "cast_define": "human"})

    def test_self_is_read(self):
        req, notes = delegation.request({"gate": "self", "cast_define": "self"})
        self.assertEqual(req, {"gate": "self", "cast_define": "self"})
        self.assertEqual(notes, [])

    def test_unknown_values_and_shapes_fail_closed(self):
        for raw in ({"gate": "Self"}, {"gate": True}, {"gate": "agent"}, "self", ["self"]):
            with self.subTest(raw=raw):
                req, notes = delegation.request(raw)
                self.assertEqual(req["gate"], "human")
                self.assertTrue(notes)

    def test_collection_policy_gate_self_is_a_deprecated_alias(self):
        req, notes = delegation.request(None, {"gate": "self"})
        self.assertEqual(req["gate"], "self")
        self.assertIn("deprecated", notes[0])

    def test_project_setting_overrides_the_alias(self):
        req, _ = delegation.request({"gate": "human"}, {"gate": "self"})
        self.assertEqual(req["gate"], "human")


class TestResolve(_ProjectCase):

    def test_refs_collected_from_frames_and_config(self):
        self._frame("01", "cast: [person:a, local-figure]\nlocus: the-shore")
        self._frame("02", "cast: [person:b]\nlocus: locus:the-shore")
        refs = delegation.referenced(self.proj, {"locus": "the-house"})
        self.assertEqual(refs, ["locus:the-house", "locus:the-shore", "person:a", "person:b"])

    def test_resolves_against_the_projects_folk_collection(self):
        self._frame("01", "cast: [person:a]")
        folk = _folk({"person:a": AGENT})
        self._resolve(None, folk, config={"folk_collection": "fiction"})
        self.assertEqual(folk.calls, [("person:a", "fiction")])
        self._resolve(None, folk)
        self.assertEqual(folk.calls[-1], ("person:a", "dreams-personal"))

    def test_self_with_an_all_agent_cast_is_self(self):
        self._frame("01", "cast: [person:a, person:b]")
        d = self._resolve({"gate": "self"}, _folk({"person:a": AGENT, "person:b": AGENT}))
        self.assertEqual(d.gate, "self")
        self.assertEqual(d.limits, [])

    def test_one_human_entity_caps_the_gate(self):
        self._frame("01", "cast: [person:a, person:real]")
        d = self._resolve({"gate": "self"}, _folk({"person:a": AGENT, "person:real": HUMAN}))
        self.assertEqual(d.gate, "human")
        self.assertEqual(d.limits, ["person:real depict: human"])

    def test_a_project_cannot_raise_above_human_by_itself(self):
        self._frame("01", "cast: [person:a]")
        d = self._resolve(None, _folk({"person:a": AGENT}))
        self.assertEqual(d.gate, "human")

    def test_a_project_with_no_folk_refs_follows_its_own_request(self):
        self._frame("01", "cast: [local-figure]")
        d = self._resolve({"gate": "self", "cast_define": "self"}, _folk({}))
        self.assertEqual((d.gate, d.cast_define), ("self", "self"))

    def test_depict_none_is_forbidden_whatever_the_request(self):
        self._frame("01", "cast: [person:a]\nlocus: the-shore")
        for state in (None, {"gate": "self"}):
            with self.subTest(state=state):
                d = self._resolve(state, _folk({"person:a": NONE, "locus:the-shore": AGENT}))
                self.assertEqual(d.forbidden, ["person:a"])
                self.assertEqual(d.gate, "human")

    def test_unresolvable_ref_counts_as_human_and_is_reported(self):
        self._frame("01", "cast: [person:a]")
        d = self._resolve({"gate": "self"}, _folk({}, missing={"person:a"}))
        self.assertEqual(d.gate, "human")
        self.assertEqual(d.forbidden, [])
        self.assertTrue(d.errors)

    def test_old_folk_without_delegation_counts_as_human(self):
        self._frame("01", "cast: [person:a]")
        d = self._resolve({"gate": "self"}, _folk({"person:a": None}))
        self.assertEqual(d.gate, "human")
        self.assertIn("no delegation", d.errors[0])

    def test_unknown_folk_level_counts_as_human(self):
        self._frame("01", "cast: [person:a]")
        d = self._resolve({"gate": "self"}, _folk({"person:a": {"depict": "sure"}}))
        self.assertEqual(d.gate, "human")

    def test_basis_is_carried_through(self):
        self._frame("01", "cast: [person:a]")
        d = self._resolve(None, _folk({"person:a": {**AGENT, "basis": "consented"}}))
        self.assertEqual(d.as_dict()["entities"][0]["basis"], "consented")


class _Coll:
    policy = {}


class TestPreflightCheck(_ProjectCase):

    def _proj(self, state=None, delegated=False):
        p = project.Project(name="a-project", path=self.proj, collection="personal")
        p.delegation_raw = state
        p.gate = project.Gate(state=project.GATE_OK, cleared_for="test", delegated=delegated)
        return p

    def test_passes_for_a_human_gate(self):
        self._frame("01", "cast: [person:real]")
        c = preflight.check_delegation(_Coll(), self._proj(), resolver=_folk({"person:real": HUMAN}))
        self.assertEqual(c.state, preflight.PASS)

    def test_refuses_a_forbidden_entity_even_with_a_human_gate(self):
        self._frame("01", "cast: [person:a]")
        c = preflight.check_delegation(_Coll(), self._proj(), resolver=_folk({"person:a": NONE}))
        self.assertEqual(c.state, preflight.FAIL)
        self.assertIn("person:a", c.detail)

    def test_refuses_an_agent_gate_capped_by_folk(self):
        self._frame("01", "cast: [person:a, person:real]")
        c = preflight.check_delegation(
            _Coll(), self._proj({"gate": "self"}, delegated=True),
            resolver=_folk({"person:a": AGENT, "person:real": HUMAN}))
        self.assertEqual(c.state, preflight.FAIL)
        self.assertIn("person:real depict: human", c.detail)

    def test_refuses_an_agent_gate_the_project_never_granted(self):
        self._frame("01", "cast: [person:a]")
        c = preflight.check_delegation(_Coll(), self._proj(None, delegated=True),
                                       resolver=_folk({"person:a": AGENT}))
        self.assertEqual(c.state, preflight.FAIL)

    def test_allows_an_agent_gate_where_delegated(self):
        self._frame("01", "cast: [person:a]")
        c = preflight.check_delegation(_Coll(), self._proj({"gate": "self"}, delegated=True),
                                       resolver=_folk({"person:a": AGENT}))
        self.assertEqual(c.state, preflight.PASS)
        self.assertIn("gate self", c.detail)


class TestGateFlag(unittest.TestCase):

    def test_only_literal_true_marks_a_gate_delegated(self):
        # No approved_commit: _resolve_gate returns BROKEN before touching git,
        # with the parsed fields already set.
        for raw, expected in ((True, True), ("true", False), (1, False), (None, False)):
            with self.subTest(raw=raw):
                gate = project._resolve_gate({"delegated": raw}, Path("."), "", None)
                self.assertEqual(gate.state, project.GATE_BAD_COMMIT)
                self.assertEqual(gate.delegated, expected)


if __name__ == "__main__":
    unittest.main()
