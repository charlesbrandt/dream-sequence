"""A single dream project: declared state plus everything derived from disk.

Nothing derived is ever written back. ``state.yaml`` is human-authored only,
which is what makes the sync timer's auto-commit rule safe to apply blindly.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import gitstate, yamlio

PHASES = ("draft", "storyboard", "test", "final", "shipped")
PROJECT_STATUSES = ("active", "paused", "abandoned", "done")

# Files whose contents a gate covers. A change to any of these since the
# approved commit makes the gate stale. `prompts/` is the compiled, fully
# resolved text that is actually submitted, so it covers every source the
# compiler draws on regardless of where those sources live.
GATED_TEXT = ["frames", "cast", "config.yaml", "README.md", "prompts"]

GATE_OK = "ok"
GATE_NONE = "none"
GATE_STALE = "stale"
GATE_UNPUSHED = "unpushed"
GATE_BAD_COMMIT = "bad_commit"


@dataclass
class Gate:
    state: str = GATE_NONE
    cleared_for: str = ""
    approved_commit: str = ""
    approved_by: str = ""
    approved_at: str = ""
    # True when an agent wrote this gate under delegation (`delegated: true`
    # in the gate block, docs/design/per-project-delegation.md). preflight
    # refuses such a gate unless the project's effective delegation is
    # `gate: self`. Anything but a literal true means a human wrote it.
    delegated: bool = False
    changed_paths: list[str] = field(default_factory=list)

    def describe(self) -> str:
        if self.state == GATE_NONE:
            return "— not gated"
        if self.state == GATE_OK:
            return f"OK cleared for: {self.cleared_for}"
        if self.state == GATE_STALE:
            n = len(self.changed_paths)
            return f"STALE ({n} text edit{'s' if n != 1 else ''} since)"
        if self.state == GATE_UNPUSHED:
            return "UNPUSHED (approved commit not on remote)"
        if self.state == GATE_BAD_COMMIT:
            return "BROKEN (approved commit not found)"
        return self.state

    def allows(self, phase: str) -> bool:
        return self.state == GATE_OK and self.cleared_for == phase


@dataclass
class Render:
    slug: str = ""
    model: str = ""
    status: str = ""
    path: str = ""
    rating: str | None = None
    raw: dict = field(default_factory=dict)


@dataclass
class Project:
    name: str
    path: Path
    collection: str
    title: str = ""
    phase: str = "draft"
    status: str = "active"
    gate: Gate = field(default_factory=Gate)
    # state.yaml's raw `delegation:` block; dreamkit/delegation.py resolves it
    # against folk. Kept raw so loading a project never shells out to folk.
    delegation_raw: object = None
    frames: list[str] = field(default_factory=list)
    renders: list[Render] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def rendered_slugs(self) -> set[str]:
        return {r.slug for r in self.renders if r.status == "complete"}

    @property
    def frame_slugs(self) -> list[str]:
        return [Path(f).stem for f in self.frames]

    @property
    def unrendered(self) -> list[str]:
        done = self.rendered_slugs
        return [s for s in self.frame_slugs if s not in done]


def _read_jsonl(path: Path, errors: list[str]) -> list[dict]:
    if not path.exists():
        return []
    records = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}:{n}: {exc.msg}")
            continue
        if isinstance(obj, dict):
            records.append(obj)
        else:
            errors.append(f"{path.name}:{n}: expected an object")
    return records


def _resolve_gate(raw: dict, repo: Path, subdir: str, git: gitstate.GitState) -> Gate:
    if not raw:
        return Gate()
    gate = Gate(
        state=GATE_OK,
        cleared_for=str(raw.get("cleared_for", "")),
        approved_commit=str(raw.get("approved_commit", "")),
        approved_by=str(raw.get("approved_by", "")),
        approved_at=str(raw.get("approved_at", "")),
        delegated=raw.get("delegated") is True,
    )
    if not gate.approved_commit:
        gate.state = GATE_BAD_COMMIT
        return gate
    if not gitstate.commit_exists(repo, gate.approved_commit):
        gate.state = GATE_BAD_COMMIT
        return gate

    changed = gitstate.paths_changed_since(repo, gate.approved_commit, subdir, GATED_TEXT)
    if changed:
        gate.state = GATE_STALE
        gate.changed_paths = changed
        return gate

    # Uncommitted edits to gated text count as staleness too -- they are not in
    # any commit, so a diff against the approved commit cannot see them.
    prefix = f"{subdir}/" if subdir else ""
    pending = [
        p for p in git.dirty_human
        if p.startswith(prefix)
        and any(p[len(prefix):].startswith(g) for g in GATED_TEXT)
    ]
    if pending:
        gate.state = GATE_STALE
        gate.changed_paths = pending
        return gate

    if not gitstate.commit_on_remote(repo, gate.approved_commit, git.upstream):
        gate.state = GATE_UNPUSHED
    return gate


def load(path: Path, collection: str, repo: Path, git: gitstate.GitState) -> Project:
    """Load the project rooted at *path* inside collection repo *repo*."""
    proj = Project(name=path.name, path=path, collection=collection)
    subdir = str(path.relative_to(repo)) if path != repo else ""

    state_file = path / "state.yaml"
    raw: dict = {}
    if state_file.exists():
        try:
            raw = yamlio.load(state_file)
        except Exception as exc:
            proj.errors.append(f"state.yaml: {exc}")
    else:
        proj.errors.append("no state.yaml")

    proj.title = str(raw.get("title") or path.name)
    proj.phase = str(raw.get("phase") or "draft")
    proj.status = str(raw.get("status") or "active")
    if proj.phase not in PHASES:
        proj.errors.append(f"unknown phase {proj.phase!r}")
    if proj.status not in PROJECT_STATUSES:
        proj.errors.append(f"unknown status {proj.status!r}")

    gate_raw = raw.get("gate") or {}
    if gate_raw and not isinstance(gate_raw, dict):
        proj.errors.append("gate: expected a mapping")
        gate_raw = {}
    if gate_raw.get("approved_commit") not in (None, ""):
        written = yamlio.scalar_text(state_file, "gate", "approved_commit")
        if written:
            gate_raw = {**gate_raw, "approved_commit": written}
    proj.gate = _resolve_gate(gate_raw, repo, subdir, git)
    proj.delegation_raw = raw.get("delegation")

    frames_dir = path / "frames"
    if frames_dir.is_dir():
        proj.frames = sorted(p.name for p in frames_dir.glob("*.md"))

    for rec in _read_jsonl(path / "renders" / "manifest.jsonl", proj.errors):
        proj.renders.append(
            Render(
                slug=str(rec.get("slug", "")),
                model=str(rec.get("model", "")),
                status=str(rec.get("status", "")),
                path=str(rec.get("path", "")),
                rating=rec.get("rating"),
                raw=rec,
            )
        )
    return proj


def discover(repo: Path, collection: str, git: gitstate.GitState) -> list[Project]:
    """Every project directory in a collection repo, sorted by name."""
    projects = []
    for child in sorted(repo.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        if not (child / "state.yaml").exists() and not (child / "frames").is_dir():
            continue
        projects.append(load(child, collection, repo, git))
    return projects
