#!/usr/bin/env python3
"""Propose axis values for a BVH clip, such as a new capture, by measuring it.

Fills in what the hips and feet can answer (idle/walk/run, direction, start/stop)
and says why it left the rest empty. It prints a proposal and writes nothing:
look at the clip, then put what is true on its card.

    motion_classify.py clip.bvh [more.bvh ...]
    motion_classify.py --score        # check it against the labelled clips in motion-library/
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

from dreamkit import motion_measure as mm

LIBRARY = Path(__file__).resolve().parent.parent / "motion-library"


def report(path):
    m = mm.measure(path)
    lines = [f"{path}  ({m.seconds:.1f}s, {m.skeleton} skeleton)",
             f"  action     {m.action or '?':9} {m.why}",
             f"  direction  {m.direction or '?':9}" + (f" {m.steady:.0%} of moving time" if m.direction else ""),
             f"  phase      {m.phase or '?':9}" + (" from speed at the start and end" if m.phase else "")]
    card = [f"  {key}: [{value}]" for key, value in
            (("action", m.action), ("direction", m.direction), ("phase", m.phase)) if value]
    lines += ["  proposed for the card:", *("  " + c for c in card)] if card else ["  nothing to propose"]
    return "\n".join(lines)


class Tally:
    def __init__(self):
        self.right = self.wrong = self.silent = 0

    def add(self, want, got):
        if not got:
            self.silent += 1
        elif got == want:
            self.right += 1
        else:
            self.wrong += 1

    def __str__(self):
        answered = self.right + self.wrong
        share = f"{100 * self.right / answered:3.0f}%" if answered else "  - "
        return f"{share} right of {answered:3} answered   ({self.silent} left unanswered)"


def score_100style():
    """Every other style. The thresholds were chosen with these sets in view: a regression check."""
    root = LIBRARY / "100style" / "100STYLE"
    labels = {"FW": ("walk", "forward"), "BW": ("walk", "backward"), "SW": ("walk", "sideways"),
              "FR": ("run", "forward"), "BR": ("run", "backward"), "SR": ("run", "sideways"), "ID": ("idle", "")}
    action, direction = Tally(), Tally()
    cuts = sorted(csv.DictReader(open(root / "Frame_Cuts.csv")), key=lambda r: r["STYLE_NAME"])
    for row in cuts[1::2]:
        for suffix, (act, way) in labels.items():
            path = root / row["STYLE_NAME"] / f"{row['STYLE_NAME']}_{suffix}.bvh"
            start, stop = row[f"{suffix}_START"], row[f"{suffix}_STOP"]
            if path.exists() and start.isdigit():
                m = mm.measure(path, (int(start), min(int(stop), int(start) + 1800)))
                action.add(act, m.action)
                if way:
                    direction.add(way, m.direction)
    print(f"100STYLE, held-out styles\n  action     {action}\n  direction  {direction}")


def score_accad():
    labels = [(r"_Walk1?$", "walk", "forward", ""), (r"_WalkBack(wards)?$", "walk", "backward", ""),
              (r"_Run$", "run", "forward", ""), (r"_RunBack(wards)?$", "run", "backward", ""),
              (r"_SideStep(Left|Right)$", "", "sideways", ""), (r"_Stand$", "idle", "", ""),
              (r"_StandTo(Walk|Run)", "", "", "start"), (r"_(Walk|Run)ToStand$", "", "", "stop")]
    tallies = {"action": Tally(), "direction": Tally(), "phase": Tally()}
    for path in sorted((LIBRARY / "accad").rglob("*.bvh")):
        if "__MACOSX" in path.parts or path.name.startswith("._"):
            continue
        for pattern, *wants in labels:
            if re.search(pattern, re.sub(r"T2$", "", path.stem)):
                m = mm.measure(path)
                for (axis, tally), want in zip(tallies.items(), wants):
                    if want:
                        tally.add(want, getattr(m, axis))
                break
    print("ACCAD, labels from filenames")
    for axis, tally in tallies.items():
        print(f"  {axis:10} {tally}")


def score_cmu():
    rows = [json.loads(line) for line in (LIBRARY / "index.jsonl").read_text().splitlines()]
    own = [(r["path"], r["description"].split("  [")[0].strip().lower()) for r in rows if r["source"] == "cmu"]
    sets = {"walk": [p for p, d in own if d == "walk"],
            "run": [p for p, d in own if d in ("run", "jog", "run/jog")],
            "dance": [p for p, d in own if re.search(r"salsa|charleston|\bdance", d) and not re.search("walk|run", d)]}
    print("CMU, by description (for dance the right answer is no answer)")
    for name, paths in sets.items():
        said = Counter(mm.measure(LIBRARY / p).action or "no answer" for p in paths)
        print(f"  {name:6} {len(paths):3} clips -> " + ", ".join(f"{k} {n}" for k, n in said.most_common()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clips", nargs="*")
    ap.add_argument("--score", action="store_true")
    args = ap.parse_args()
    if args.score:
        if not LIBRARY.is_dir():
            sys.exit(f"no motion library on this host ({LIBRARY})")
        score_100style()
        score_accad()
        score_cmu()
        return 0
    if not args.clips:
        ap.error("give a .bvh file, or --score")
    failed = 0
    for clip in args.clips:
        try:
            print(report(clip))
        except (OSError, ValueError) as exc:
            print(f"{clip}: {exc}", file=sys.stderr)
            failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main())
