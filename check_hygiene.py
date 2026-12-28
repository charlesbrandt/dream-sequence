#!/usr/bin/env python3
"""Fail if files contain anything that identifies a person or a deployment.

Run before every public release, over the working tree of this repo or of an
export directory:

    ./check_hygiene.py [path ...]        # default: this repo's tracked + untracked files
    ./check_hygiene.py --commits A..B    # every commit a push would publish

A push publishes history, not just the final files, so ``--commits`` reads each
commit's message and added lines. Run it from a pre-push hook.

The patterns shipped here are generic: private addresses, home-directory
paths, real-looking emails, ssh remotes. Anything that names *you* (your name,
your machines, your projects) must not be written into a public file, so it
lives in ``~/.config/dreams/hygiene_local.py`` (override with
``$DREAMS_HYGIENE_LOCAL``). Create it once per machine; never commit it:

    PATTERNS = [r"\\bjane\\b", r"\\bmybox\\b"]         # matched case-insensitively
    ALLOWED = {("LICENSE", "jane")}                  # (path suffix, text) pairs
    COMMIT_PATTERNS = [r"\\bprivate shortlist\\b"]      # only for --commits

Every pattern is case-insensitive: slugs and hostnames are lowercase.
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

GENERIC = {
    "private address": r"\b(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])(?:\.\d{1,3}){2})\b",
    "home path": r"/home/(?!<|user\b|you\b|\$)[a-z][\w.-]*",
    "personal mount": r"/media/\w+|/srv/git|~/combined\b|~/repos\b",
    "email": r"\b[\w.+-]+@(?!example\.(?:com|org|net)\b)[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}\b",
    "ssh remote": r"\b\w+@[\w.-]+:[~/]\S+|\bgit:/srv\S*",
}
BINARY = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".bvh", ".npz", ".pyc", ".glb", ".blend"}


# only for --commits: a message saying a commit was meant to stay local
COMMIT_ONLY = {"held back": r"\b(?:local only|not pushed|do not push)\b"}


def local_config() -> tuple[list[str], set[tuple[str, str]], list[str]]:
    path = Path(os.environ.get("DREAMS_HYGIENE_LOCAL") or Path.home() / ".config/dreams/hygiene_local.py")
    if not path.is_file():
        return [], set(), []
    spec = importlib.util.spec_from_file_location("hygiene_local", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return (list(getattr(mod, "PATTERNS", [])), set(getattr(mod, "ALLOWED", set())),
            list(getattr(mod, "COMMIT_PATTERNS", [])))


def files(paths: list[str]) -> list[Path]:
    if paths:
        out = []
        for p in map(Path, paths):
            out += [f for f in p.rglob("*") if f.is_file() and ".git" not in f.parts] if p.is_dir() else [p]
        return out
    root = Path(__file__).resolve().parent
    listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=root,
                            capture_output=True, text=True, check=True).stdout.split("\n")
    return [root / f for f in listed if f]


def commit_lines(revs: list[str]):
    """(commit, path, line) for each message line and added line of the commits in ``revs``."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], capture_output=True, text=True, errors="replace", check=True).stdout

    for sha in git("rev-list", "--reverse", *revs).split():
        for line in git("show", "-s", "--format=%B", sha).splitlines():
            yield sha[:7], "message", line
        path = ""
        for line in git("show", "--format=", "--unified=0", "--no-color", "--no-ext-diff", "--diff-merges=first-parent",
                        "--src-prefix=a/", "--dst-prefix=b/", sha).splitlines():
            if line.startswith("+++ "):
                path = line[6:] if line.startswith("+++ b/") else ""
            elif line.startswith("+") and path != "check_hygiene.py":
                yield sha[:7], path, line[1:]


def main(argv: list[str]) -> int:
    local, allowed, commit_local = local_config()
    if not local:
        print("warning: no local patterns loaded (~/.config/dreams/hygiene_local.py); "
              "personal names will not be caught", file=sys.stderr)
    rules = {name: re.compile(p, re.I) for name, p in GENERIC.items()}
    rules.update({f"local:{i}": re.compile(p, re.I) for i, p in enumerate(local)})
    hits = 0
    if argv[:1] == ["--commits"]:
        rules.update({name: re.compile(p, re.I) for name, p in COMMIT_ONLY.items()})
        rules.update({f"local-commit:{i}": re.compile(p, re.I) for i, p in enumerate(commit_local)})
        for sha, path, line in commit_lines(argv[1:]):
            for name, rx in rules.items():
                for m in rx.finditer(line):
                    if any(path.endswith(s) and m.group(0).lower() == t.lower() for s, t in allowed):
                        continue
                    hits += 1
                    print(f"{sha} {path}: {name}: {m.group(0)}")
        print(f"{hits} finding(s)")
        return 1 if hits else 0
    for f in files(argv):
        if f.suffix.lower() in BINARY or f.resolve() == Path(__file__).resolve():
            continue
        try:
            text = f.read_text(errors="strict")
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for name, rx in rules.items():
                for m in rx.finditer(line):
                    if any(str(f).endswith(s) and m.group(0).lower() == t.lower() for s, t in allowed):
                        continue
                    hits += 1
                    print(f"{f}:{n}: {name}: {m.group(0)}")
    print(f"{hits} finding(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
