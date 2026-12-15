#!/usr/bin/env python3
"""Search the local motion-capture library (BVH clips outside git).

The clips live in ``<workspace>/motion-library/{cmu,100style,accad}``; a host
without them has nothing to search. ``motions.py`` is the index of movements we
have made or vetted; this is the raw catalogue behind it.

Every clip is read on the same axes, whatever its source calls things: action,
manner, direction, phase, interaction (see dreamkit/motion_axes.py). Search words
are recognised as axis values where possible and matched as text otherwise. A clip
that does not record an axis you asked about is kept and ranked last; a clip that
records a different value is left out.

    motion_library.py --build         # (re)write index.jsonl, checking every file
    motion_library.py tired walk      # words are understood where they can be
    motion_library.py walk --manner drunk --direction backward
    motion_library.py --action pick-up --interaction box
    motion_library.py wave -n 50
    motion_library.py --facets        # the values in use, with clip counts
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from dreamkit import motion_axes as axes

ROOT = Path(__file__).resolve().parent.parent / "motion-library"
INDEX = ROOT / "index.jsonl"
LICENSES = {
    "cmu": "free for all uses; no reselling the data (mocap.cs.cmu.edu, read 2026-12-15)",
    "100style": "CC-BY-4.0, credit 'The 100STYLE Dataset - Ian Mason'",
    "accad": "CC-BY-3.0, credit 'Open Motion Project by ACCAD/The Ohio State University'",
}
STYLE_KINDS = {
    "BR": "run backward", "BW": "walk backward", "FR": "run forward", "FW": "walk forward",
    "ID": "idle stand", "SR": "run sidestep", "SW": "walk sidestep",
}


def words(name):
    name = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[A-Z0-9])(?=[A-Z][a-z])", " ", name)
    return " ".join(name.replace("_", " ").split()).lower()


def cmu_descriptions():
    out, subject = {}, ""
    for line in (ROOT / "cmu" / "cmu-mocap-index-text.txt").read_text(errors="replace").splitlines():
        head = re.match(r"Subject #\d+\s*\((.*)\)", line)
        if head:
            subject = head.group(1)
        elif line.startswith("Subject #"):
            subject = ""
        row = re.match(r"(\d+_\d+)\s+(.*)", line)
        if row:
            out[row[1]] = f"{row[2].strip()}  [{subject}]" if subject else row[2].strip()
    return out


def describe(source, path, cmu):
    if source == "cmu":
        return cmu.get(path.stem, "no description")
    if source == "100style":
        style, _, kind = path.stem.rpartition("_")
        label = STYLE_KINDS.get(kind, "transitions" if kind.startswith("TR") else kind)
        return f"{words(style)} - {label}"
    return words(path.stem)


def measure(path):
    """(seconds, problem or None): compares the declared frame count to the rows."""
    text = path.read_text(errors="replace")
    head = re.search(r"Frames:\s*(\d+)\s+Frame Time:\s*([\d.eE+-]+)[^\n]*\n", text)
    if not head:
        return None, "no MOTION header"
    declared = int(head[1])
    rows = sum(1 for line in text[head.end():].splitlines() if line.strip())
    problem = None if rows == declared else f"declares {declared} frames, has {rows}"
    return round(rows * float(head[2]), 1), problem


def build():
    cmu, rows, bad = cmu_descriptions(), [], 0
    for source in LICENSES:
        for path in sorted((ROOT / source).rglob("*")):
            if path.suffix.lower() != ".bvh" or "__MACOSX" in path.parts or path.name.startswith("._"):
                continue
            seconds, problem = measure(path)
            row = {"source": source, "path": str(path.relative_to(ROOT)),
                   "description": describe(source, path, cmu), "seconds": seconds}
            if problem:
                row["problem"] = problem
                bad += 1
            rows.append(row)
    INDEX.write_text("".join(json.dumps(r) + "\n" for r in rows))
    for source in LICENSES:
        mine = [r for r in rows if r["source"] == source]
        hours = sum(r["seconds"] or 0 for r in mine) / 3600
        print(f"{source:9} {len(mine):5} clips  {hours:5.1f} h  {LICENSES[source]}")
    print(f"{len(rows)} clips indexed, {bad} with problems")
    for r in [r for r in rows if "problem" in r][:15]:
        print(f"  ! {r['path']}: {r['problem']}")


def search(rows, terms, source=None, performer=None):
    """[(row, facets, notes)] for the clips that fit, best first."""
    found = []
    for row in rows:
        if source and row["source"] != source:
            continue
        facets = axes.clip_facets(row)
        if performer and facets.performer != performer.lower():
            continue
        result = axes.match(terms, facets)
        if result:
            found.append((result[0], row, facets, result[1]))
    found.sort(key=lambda f: f[0])
    return [f[1:] for f in found]


def show_facets(rows):
    counts = {axis: Counter() for axis in axes.AXES}
    for row in rows:
        f = axes.clip_facets(row)
        for axis in axes.AXES:
            values = f.stated.get(axis, set()) | f.inferred.get(axis, set())
            counts[axis].update(v for v in values if v in axes.VOCAB[axis])
            counts[axis]["(not recorded)"] += not values
    for axis, c in counts.items():
        missing = c.pop("(not recorded)", 0)
        print(f"{axis}  ({missing} not recorded)\n  " + ", ".join(f"{v} {n}" for v, n in c.most_common()))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("words", nargs="*")
    p.add_argument("--build", action="store_true")
    p.add_argument("--facets", action="store_true")
    p.add_argument("--source", choices=LICENSES)
    p.add_argument("--performer", help="one performer's clips: cmu-07, accad-female1, 100style")
    for axis in axes.AXES:
        p.add_argument(f"--{axis}")
    p.add_argument("-n", type=int, default=20, help="most results to show")
    a = p.parse_intermixed_args()
    if not ROOT.is_dir():
        sys.exit(f"no motion library on this host ({ROOT})")
    if a.build:
        return build()
    if not INDEX.exists():
        sys.exit("no index yet: run motion_library.py --build")
    rows = [json.loads(line) for line in INDEX.read_text().splitlines()]
    if a.facets:
        return show_facets(rows)
    terms = axes.parse(a.words, **{axis: getattr(a, axis) for axis in axes.AXES})
    found = search(rows, terms, a.source, a.performer)
    for r, facets, notes in found[: a.n]:
        flag = "  !" + r["problem"] if "problem" in r else ""
        print(f"{r['seconds'] or 0:6.1f}s  {ROOT / r['path']}\n         {r['description']}{flag}")
        line = axes.summary(facets)
        if notes:
            line += ("   " if line else "") + "(" + "; ".join(notes) + ")"
        if line:
            print(f"         {line}")
    unrecorded = sum(any("not recorded" in n for n in notes) for _, _, notes in found)
    print(f"-- {len(found)} of {len(rows)} clips"
          + (f" ({unrecorded} kept with an axis not recorded)" if unrecorded else "")
          + (f", showing {a.n}" if len(found) > a.n else ""))


if __name__ == "__main__":
    main()
