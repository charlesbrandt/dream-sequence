"""Collection discovery and the visibility boundary.

A collection is one git repo directly under the workspace root, marked by a
``COLLECTION.yaml``. The real privacy boundary is what is cloned on a given
machine -- ``private`` lives on the render host and the git server, never on a laptop.
This module is the second layer: it fails closed, showing only ``open``
collections unless a caller names another one explicitly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from . import gitstate, project, yamlio

VISIBILITIES = ("open", "private")


@dataclass
class Collection:
    name: str
    path: Path
    visibility: str = "private"  # unmarked collections are treated as private
    remote: str = ""
    policy: dict = field(default_factory=dict)
    defaults: dict = field(default_factory=dict)
    git: gitstate.GitState = field(default_factory=gitstate.GitState)
    projects: list[project.Project] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def jobs_path(self) -> Path:
        return self.path / "jobs.jsonl"


def workspace_root(explicit: str | None = None) -> Path:
    raw = explicit or os.environ.get("DREAMS_ROOT") or "~/dreams"
    return Path(raw).expanduser()


def _load_one(path: Path) -> Collection:
    coll = Collection(name=path.name, path=path)
    try:
        raw = yamlio.load(path / "COLLECTION.yaml")
    except Exception as exc:
        coll.errors.append(f"COLLECTION.yaml: {exc}")
        return coll

    coll.name = str(raw.get("name") or path.name)
    coll.visibility = str(raw.get("visibility") or "private")
    coll.remote = str(raw.get("remote") or "")
    coll.policy = raw.get("policy") or {}
    coll.defaults = raw.get("defaults") or {}
    if coll.visibility not in VISIBILITIES:
        coll.errors.append(
            f"unknown visibility {coll.visibility!r}; treating as private"
        )
        coll.visibility = "private"
    return coll


def discover(
    root: Path | None = None,
    include: list[str] | None = None,
    all_visible: bool = False,
) -> list[Collection]:
    """Collections present under *root*, filtered by visibility.

    Defaults to ``open`` only. ``include`` names extra collections to load;
    ``all_visible`` loads every collection on disk. Neither can reveal a
    collection that was never cloned here, which is the point.
    """
    root = root or workspace_root()
    include = include or []
    found: list[Collection] = []
    if not root.is_dir():
        return found

    for child in sorted(root.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        if not (child / "COLLECTION.yaml").exists():
            continue  # the toolkit repo and stray dirs land here
        coll = _load_one(child)
        if not (all_visible or coll.visibility == "open" or coll.name in include or child.name in include):
            continue
        coll.git = gitstate.read(child)
        coll.projects = project.discover(child, coll.name, coll.git)
        found.append(coll)
    return found


def find_project(
    target: str,
    root: Path | None = None,
    include: list[str] | None = None,
    all_visible: bool = False,
) -> tuple[Collection, project.Project]:
    """Resolve ``project`` or ``collection/project`` to exactly one project.

    Raises LookupError with a message meant to be printed as-is. A private
    collection has to be named -- both in the target and on disk -- so a typo
    reads as "not found" rather than quietly reaching into private work.
    """
    coll_name, _, proj_name = target.rpartition("/")
    include = list(include or []) + ([coll_name] if coll_name else [])
    colls = discover(root, include=include, all_visible=all_visible)

    found = [
        (c, p) for c in colls for p in c.projects
        if p.name == proj_name and (not coll_name or c.name == coll_name)
    ]
    if not found:
        raise LookupError(
            f"project not found: {target}\n"
            "(a private collection needs --collection <name>, and must be cloned here)"
        )
    if len(found) > 1:
        names = ", ".join(f"{c.name}/{p.name}" for c, p in found)
        raise LookupError(f"ambiguous: {names} — qualify with collection/project")
    return found[0]
