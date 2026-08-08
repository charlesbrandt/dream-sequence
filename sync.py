#!/usr/bin/env python3
"""Commit and push machine-written metadata for every collection.

Runs on a timer on the render host. The old system relied on a human remembering to run
a sync script after a render session; 150 lines of manifest sat uncommitted for
three months because nobody did. This removes the human from that loop.

It only ever commits machine-written files -- ledgers and generated manifests.
Creative text is reported and left alone, so history stays readable and nobody
finds their frame edits committed under a robot's message.

    ./sync.py              # all collections cloned here
    ./sync.py --dry-run
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dreamkit import collections as coll_mod  # noqa: E402
from dreamkit import gitstate  # noqa: E402

MACHINE_GLOBS = ("*/renders/manifest.jsonl", "*/renders/MANIFEST.md", "jobs.jsonl")


def machine_files(repo: Path) -> list[str]:
    """Repo-relative machine-written files present on disk."""
    found: set[str] = set()
    for pattern in MACHINE_GLOBS:
        for path in repo.glob(pattern):
            if path.is_file():
                found.add(str(path.relative_to(repo)))
    return sorted(found)


def run(repo: Path, *args: str, timeout: int = 120) -> tuple[int, str]:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    # Newlines only -- porcelain output leads with a significant space.
    return out.returncode, (out.stdout + out.stderr).strip("\n")


def write_status(repo: Path, text: str) -> None:
    (repo / ".sync-status").write_text(text + "\n", encoding="utf-8")


def summarise(paths: list[str]) -> str:
    manifests = sum(1 for p in paths if p.endswith("manifest.jsonl"))
    ledgers = sum(1 for p in paths if Path(p).name == "jobs.jsonl")
    generated = sum(1 for p in paths if p.endswith("MANIFEST.md"))
    bits = []
    if manifests:
        bits.append(f"{manifests} manifest{'s' if manifests > 1 else ''}")
    if ledgers:
        bits.append(f"{ledgers} job ledger{'s' if ledgers > 1 else ''}")
    if generated:
        bits.append(f"{generated} generated manifest{'s' if generated > 1 else ''}")
    return ", ".join(bits) or f"{len(paths)} file(s)"


def sync_one(coll, dry_run: bool) -> tuple[bool, str]:
    repo = coll.path
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if not (repo / ".git").exists():
        return False, "not a git repo"

    tracked = machine_files(repo)

    if dry_run:
        # Report without touching the index -- a dry run that stages files is
        # not a dry run.
        code, out = run(repo, "status", "--porcelain", "--", *tracked) if tracked else (0, "")
        staged_paths = [line[3:].strip() for line in out.splitlines() if line.strip()]
        if staged_paths:
            return True, f"would commit {summarise(staged_paths)}"
        st = gitstate.read(repo)
        if not st.upstream:
            return False, "no upstream configured"
        return True, f"would push {st.ahead} commit(s)" if st.ahead else "nothing to do"

    if tracked:
        code, out = run(repo, "add", "--", *tracked)
        if code != 0:
            return False, f"git add failed: {out[:200]}"

    code, staged = run(repo, "diff", "--cached", "--name-only")
    staged_paths = [p for p in staged.splitlines() if p.strip()]

    # Anything staged that is not machine-written would be committed under a
    # generated message. Refuse rather than write someone's frame edit away.
    stray = [p for p in staged_paths if not gitstate.is_machine_written(p)]
    if stray:
        run(repo, "reset", "-q", "--", *stray)
        staged_paths = [p for p in staged_paths if p not in stray]

    made_commit = False
    if staged_paths:
        message = f"chore(sync): {summarise(staged_paths)}"
        code, out = run(repo, "commit", "-q", "-m", message)
        if code != 0:
            return False, f"commit failed: {out[:200]}"
        made_commit = True

    st = gitstate.read(repo)
    if not st.upstream:
        return False, "no upstream configured"

    # Pull first so a push cannot fail on a race. *.jsonl uses the union merge
    # driver (see .gitattributes), so concurrent appends combine rather than
    # conflict; anything else conflicting is a real problem and stops here.
    code, out = run(repo, "pull", "--rebase", "--autostash")
    if code != 0:
        run(repo, "rebase", "--abort")
        msg = f"pull --rebase failed: {out.splitlines()[-1][:160] if out else 'unknown'}"
        write_status(repo, f"error: {now} {msg}")
        return False, msg

    code, out = run(repo, "push")
    if code != 0:
        msg = f"push failed: {out.splitlines()[-1][:160] if out else 'unknown'}"
        write_status(repo, f"error: {now} {msg}")
        return False, msg

    write_status(repo, f"ok: {now}")
    detail = f"committed {summarise(staged_paths)}, pushed" if made_commit else "already in sync"
    if st.dirty_human:
        detail += f" ({len(st.dirty_human)} text file(s) left uncommitted)"
    return True, detail


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    root = coll_mod.workspace_root(args.root)
    colls = coll_mod.discover(root, all_visible=True)
    if not colls:
        print(f"no collections under {root}")
        return 0

    failures = 0
    for coll in colls:
        ok, detail = sync_one(coll, args.dry_run)
        if not ok:
            failures += 1
        print(f"{'ok  ' if ok else 'FAIL'}  {coll.name}: {detail}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
