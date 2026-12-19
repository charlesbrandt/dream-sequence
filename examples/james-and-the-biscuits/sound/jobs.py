#!/usr/bin/env python3
"""Writes jobs.json for runner.py: every take of every sound in prompts.py."""
import json
import sys

import graphs
from prompts import MUSIC, MUSIC_TAKES, SFX

jobs = []
for name, (prompt, secs, takes) in SFX.items():
    for k in range(takes):
        out = f"sound/sfx/{name}-{k:02d}"
        jobs.append({"name": out, "graph": graphs.sfx(prompt, 1000 + k, secs, out)})
for model, takes in MUSIC_TAKES.items():
    for name, (desc, secs, bpm) in MUSIC.items():
        for k in range(takes):
            out = f"sound/music/{name}-{model}-{k:02d}"
            g = graphs.ace(desc, 2000 + k, secs, bpm, out) if model == "ace" else graphs.mm3(desc, 2000 + k, secs, out)
            jobs.append({"name": out, "graph": g})
json.dump(jobs, open(sys.argv[1] if len(sys.argv) > 1 else "jobs.json", "w"))
print(len(jobs), "jobs")
