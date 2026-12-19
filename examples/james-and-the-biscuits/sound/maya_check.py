#!/usr/bin/env python3
"""Transcribes the Maya1 takes back with whisper, as narrate.py does for VoiceStudio."""
import json

import narrate

FOLDER = narrate.HERE.parent / "renders/sound/maya1"

lines = dict(narrate.captions())
lines.update({k + "short": v for k, v in narrate.SHORT.items()})
lines["09"] = narrate.AFTER_GOODNIGHT
guests = {(who, line): text for who, d in narrate.GUEST_LINES.items() for line, text in d.items()}
index = FOLDER / "takes.json"
takes = json.loads(index.read_text()) if index.exists() else {}
for path in sorted(FOLDER.glob("*.wav")):
    if path.stem in takes:
        continue
    who, line = path.stem.split("-")[:2]
    text = guests.get((who, line)) or lines[line]
    got = narrate.hear(path)
    takes[path.stem] = {"text": text, "heard": got, "score": narrate.score(text, got),
                        "secs": round(narrate.length(path), 2)}
    index.write_text(json.dumps(takes, indent=1))
    print(path.stem, takes[path.stem]["score"], takes[path.stem]["secs"], flush=True)
