#!/usr/bin/env python3
"""Search the motion index: one card per movement or library.

Cards live in two places: the toolkit's ``motions/`` (general ones: libraries
and reusable movements) and ``<collection>/<project>/motions/`` (movements built
for one project). Searches read both; ``--collection`` adds a collection that is
not open.

A card records what a motion is and where it lives, never the material itself.
A motion that is refined over time keeps one card: ``where`` is the current best,
``versions`` says what changed, and git holds the older files.

    motions.py knead                  # every word must match somewhere in a card
    motions.py --skeleton quadruped --action walk
    motions.py happy dance            # same axes and vocabulary as motion_library.py
    motions.py --show cat-walk
    motions.py --facets               # the words already in use
    motions.py --check
"""

import argparse
import json
import sys
from pathlib import Path

from dreamkit import collections, frames, yamlio
from dreamkit import motion_axes as axes

CARDS = Path(__file__).resolve().parent / "motions"
CHOICES = {
    "skeleton": ("biped", "quadruped", "winged", "other"),
    "form": ("procedural", "keyframed", "mocap", "footage", "study"),
    "status": ("used", "tried", "untried", "wip"),
}
LISTS = ("skeleton", "subject", "action", "aka", "where", "manner", "direction", "phase", "interaction")
REQUIRED = ("title", "skeleton", "action", "form", "status", "where", "license")
# Fields a search word can match, best first.
RANK = (("id",), ("action",), ("aka", "title"), ("subject", "skeleton"), ("body",))


def load(folder=CARDS, project=""):
    cards = []
    for path in sorted(folder.glob("*.md")):
        try:
            front, body = frames.parse_md(path)
        except Exception as exc:
            raise SystemExit(f"{path}: {exc}")
        card = {**front, "id": path.stem, "body": body, "path": path, "project": project}
        for key in LISTS:
            value = card.get(key) or []
            card[key] = [str(v) for v in (value if isinstance(value, list) else [value])]
        cards.append(card)
    return cards


def load_all(root, include=()):
    """Toolkit cards plus every discovered project's ``motions/`` cards."""
    cards = load()
    for coll in collections.discover(root, include=list(include)):
        for proj in coll.projects:
            folder = proj.path / "motions"
            if folder.is_dir():
                cards += load(folder, f"{coll.name}/{proj.name}")
    return cards


def text(card, key):
    value = card.get(key, "")
    return " ".join(value) if isinstance(value, list) else str(value)


def score(card, word):
    """Higher is a better field; 0 is no match. Words match from their start."""
    for i, keys in enumerate(RANK):
        haystack = " ".join(text(card, k) for k in keys).lower()
        if any(t.startswith(word) for t in haystack.replace("-", " ").replace("/", " ").split()) or word == haystack:
            return len(RANK) - i
    return 0


def facets(card):
    stated = {a: set(card.get(a) or ()) for a in axes.AXES if card.get(a)}
    said = " ".join(text(card, k) for k in ("title", "aka"))
    return axes.Facets(stated, axes.infer(said), axes.normalise(said))


def search(cards, words=(), **filters):
    """Cards matching every word and every filter, best match first.

    A card's notes count only when no card matches on its fields: notes say
    things like "not a walk".
    """
    terms = axes.parse(words, **{a: filters.pop(a, None) for a in axes.AXES})
    found = []
    for card in cards:
        if any(want and want.lower() not in text(card, key).lower().split() for key, want in filters.items()):
            continue
        # A word found in the card's own fields wins; otherwise ask the axes, where
        # a related value or an unrecorded axis ranks below any direct hit.
        scores, f = [], facets(card)
        for term in terms:
            s = score(card, term.word)
            if s <= 1:
                result = axes.match_term(term, f)
                if result and result[0] >= axes.INFERRED:
                    s = 3
                elif result and result[0] in (axes.CLOSE, axes.MISSING):
                    s = 1.5 if result[0] == axes.CLOSE else 1.1
            scores.append(s)
        if all(scores) and (not scores or max(scores) != 1.1):
            status = card.get("status")
            order = CHOICES["status"].index(status) if status in CHOICES["status"] else len(CHOICES["status"])
            found.append((-sum(scores), order, card["id"], all(s > 1 for s in scores), card))
    if any(row[3] for row in found):
        found = [row for row in found if row[3]]
    return [row[-1] for row in sorted(found, key=lambda r: r[:3])]


def locate(where, root):
    """A URL as written; a workspace path marked when this host lacks it."""
    if "://" in where or (root / where).expanduser().exists():
        return where
    return f"{where}  (not on this host)"


def check(cards, root):
    private = {p.name for p in root.iterdir() if p.is_dir() and is_private(p)} if root.is_dir() else set()
    private.add("private")
    problems = []
    ids = [c["id"] for c in cards]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(f"{dup}: id used by more than one card")
    for card in cards:
        say = lambda msg: problems.append(f"{card['id']}: {msg}")
        for key in REQUIRED:
            if not card.get(key):
                say(f"missing {key}")
        for key, allowed in CHOICES.items():
            for value in text(card, key).split():
                if value not in allowed:
                    say(f"{key} {value!r} is not one of {', '.join(allowed)}")
        versions = card.get("versions")
        if versions is not None:
            rows = versions if isinstance(versions, list) else []
            numbers = [r.get("v") for r in rows if isinstance(r, dict) and r.get("note")]
            if not rows or len(numbers) != len(rows) or numbers != list(range(1, len(rows) + 1)):
                say("versions must be a list of {v, date, note}, numbered from 1, oldest first")
        for axis in ("direction", "phase"):
            for value in card.get(axis) or ():
                if value not in axes.VOCAB[axis]:
                    say(f"{axis} {value!r} is not one of {', '.join(axes.VOCAB[axis])}")
        for where in card["where"]:
            if Path(where).parts[:1] and Path(where).parts[0] in private:
                say(f"points into a private collection: {where}")
    return problems


def is_private(folder):
    descriptor = folder / "COLLECTION.yaml"
    return descriptor.exists() and yamlio.load(descriptor).get("visibility") != "open"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("words", nargs="*")
    filters = ("skeleton", "subject", "form", "status", *axes.AXES)
    for key in filters:
        ap.add_argument(f"--{key}")
    ap.add_argument("--show", metavar="ID")
    ap.add_argument("--facets", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--collection", action="append", default=[], help="also read this non-open collection")
    ap.add_argument("--root", help="workspace root (default $DREAMS_ROOT or ~/dreams)")
    args = ap.parse_args(argv)
    root = collections.workspace_root(args.root)
    cards = load_all(root, args.collection)

    if args.check:
        problems = check(cards, root)
        print("\n".join(problems) or f"{len(cards)} cards OK")
        return 1 if problems else 0
    if args.facets:
        for key in ("skeleton", "subject", *axes.AXES, "form", "status"):
            print(f"{key}: {', '.join(sorted({v for c in cards for v in text(c, key).split()}))}")
        return 0
    if args.show:
        card = next((c for c in cards if c["id"] == args.show), None)
        if card is None:
            print(f"no card {args.show!r}", file=sys.stderr)
            return 1
        print(card["path"].read_text(encoding="utf-8").rstrip())
        print("\nOn this host:", *(locate(w, root) for w in card["where"]), sep="\n  ")
        return 0

    found = search(cards, args.words, **{k: getattr(args, k) for k in filters})
    if args.json:
        print(json.dumps(found, indent=2, default=str))
        return 0
    if not found:
        print("no match; try fewer words or --facets. A newly invented motion deserves a card.")
        return 0
    for card in found:
        print(f"{card['id']:28} {card.get('status', '?'):8} {card.get('form', '?'):10} {card.get('title', '')}"
              + (f"  [{card['project']}]" if card["project"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
