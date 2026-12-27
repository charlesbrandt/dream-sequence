"""Git state for a collection repo.

Two things matter here and nowhere else in the toolkit:

* the human/machine split -- machine-written files may be auto-committed by the
  sync timer, human-written files never are, they get surfaced as drift;
* whether a commit has actually reached the remote, since a gate that names an
  unpushed commit is not a real gate.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# Paths the machine writes. Anything else in a collection is human-authored.
# Matched against the repo-relative path of each changed file.
MACHINE_SUFFIXES = (
    "/renders/manifest.jsonl",
    "/renders/MANIFEST.md",
)
MACHINE_NAMES = ("jobs.jsonl",)


def is_machine_written(rel_path: str) -> bool:
    if rel_path in MACHINE_NAMES or Path(rel_path).name in MACHINE_NAMES:
        return True
    return any(("/" + rel_path).endswith(s) for s in MACHINE_SUFFIXES)


def _git(repo: Path, *args: str) -> str:
    """Run git in *repo*, returning stdout. Empty string on failure."""
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    # Strip newlines only. `git status --porcelain` uses a fixed 3-char prefix
    # ("XY "), so a bare .strip() would eat the leading space of the first entry
    # and slice a character off that path.
    return out.stdout.strip("\n") if out.returncode == 0 else ""


@dataclass
class GitState:
    is_repo: bool = False
    branch: str = ""
    head: str = ""
    upstream: str = ""
    ahead: int = 0
    behind: int = 0
    dirty_human: list[str] = field(default_factory=list)
    dirty_machine: list[str] = field(default_factory=list)
    last_commit_iso: str = ""
    sync_error: str = ""

    @property
    def clean(self) -> bool:
        return not self.dirty_human and not self.dirty_machine

    @property
    def synced(self) -> bool:
        """Everything committed and nothing waiting to go out."""
        return self.clean and self.ahead == 0 and bool(self.upstream)


def read(repo: Path) -> GitState:
    st = GitState()
    if not (repo / ".git").exists():
        return st
    st.is_repo = True
    st.branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    st.head = _git(repo, "rev-parse", "HEAD")
    st.last_commit_iso = _git(repo, "log", "-1", "--format=%cI")
    st.upstream = _git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")

    if st.upstream:
        counts = _git(repo, "rev-list", "--left-right", "--count", f"{st.upstream}...HEAD")
        parts = counts.split()
        if len(parts) == 2:
            st.behind, st.ahead = int(parts[0]), int(parts[1])

    # Every untracked file, not just its directory: a first render leaves an
    # untracked renders/ folder that holds only machine-written files.
    for line in _git(repo, "status", "--porcelain", "--untracked-files=all").splitlines():
        rel = line[3:].strip()
        if " -> " in rel:  # rename
            rel = rel.split(" -> ", 1)[1]
        if not rel:
            continue
        (st.dirty_machine if is_machine_written(rel) else st.dirty_human).append(rel)

    marker = repo / ".sync-status"
    if marker.exists():
        text = marker.read_text(encoding="utf-8", errors="replace").strip()
        if text.startswith("error:"):
            st.sync_error = text[len("error:"):].strip()

    return st


def commit_exists(repo: Path, commit: str) -> bool:
    return _git(repo, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}") != ""


def commit_on_remote(repo: Path, commit: str, upstream: str) -> bool:
    """True if *commit* is an ancestor of the upstream tracking branch."""
    if not upstream:
        return False
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, upstream],
            capture_output=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0


def paths_changed_since(repo: Path, commit: str, subdir: str, paths: list[str]) -> list[str]:
    """Repo-relative paths under *subdir* that differ between *commit* and HEAD.

    Used for gate staleness: only changes to gated *text* invalidate a gate, so
    a manifest commit landing after approval does not knock the gate over.
    """
    scoped = [f"{subdir}/{p}" if subdir else p for p in paths]
    out = _git(repo, "diff", "--name-only", commit, "HEAD", "--", *scoped)
    return [line for line in out.splitlines() if line.strip()]
