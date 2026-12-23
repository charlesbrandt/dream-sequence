#!/usr/bin/env python3
"""Writes ../renders/sound/index.html: every mix side by side, then the narrators and the friends' lines."""
import html
import json
from pathlib import Path

R = Path(__file__).resolve().parent.parent / "renders/sound"
NOTES = {
    "effects-only": "Hand-timed effects only: footsteps, knife, dough, paws, guests. No voice, no music.",
    "music-and-effects": "The same, with a quiet score that grows when friends arrive.",
    "narrated": "Librarian voice (VoiceStudio), tightened lines, ACE-Step music.",
    "narrated-mm3": "The same narration with MiniMax Music 3 instead.",
    "narrated-grandpa": "Grandpa voice (VoiceStudio).",
    "narrated-maya": "Bedtime voice (Maya1).",
    "readaloud": "Longer film: shots stretched so the whole page is read. Librarian, ACE-Step.",
    "readaloud-maya": "Longer film, Maya1 bedtime voice, MiniMax Music.",
    "condensed-music-and-effects": "Music and effects at the film's own length; of the friends only Amara speaks.",
    "readaloud-neighbour": "Longer film, Maya1 neighbour voice, ACE-Step.",
    "model-audio-only": "Comparison: sound made by the video-to-audio model from the picture alone. Nothing placed by hand.",
}
for f in sorted((R / "mixes").glob("*.mp4")):  # versions made on a newer render, or kept aside
    base = f.stem.rsplit("-", 1)[0] if f.stem.endswith(("-v10", "-prev")) else None
    if f.stem not in NOTES and base in NOTES:
        what = "on the v10 render" if f.stem.endswith("-v10") else "the version before v10 (older picture)"
        NOTES[f.stem] = f"{NOTES[base]} ({what})"
rows = []
for name, note in NOTES.items():
    f = R / f"mixes/{name}.mp4"
    if f.exists():
        rows.append(f'<section><h2>{name}</h2><p>{html.escape(note)}</p><video controls preload="none" src="mixes/{name}.mp4" width="576"></video></section>')

def clips(folder, pattern, title, show=6):
    files = sorted((R / folder).glob(pattern))[:show]
    if not files:
        return ""
    items = "".join(f'<li>{f.stem} <audio controls preload="none" src="{folder}/{f.name}"></audio></li>' for f in files)
    return f"<h3>{title}</h3><ul>{items}</ul>"

voices = (clips("maya1", "bedtime-01-s1.wav", "Maya1 bedtime narrator, page 1") + clips("maya1", "neighbour-01-s1.wav", "Maya1 neighbour narrator, page 1")
          + clips("voice", "librarian-01-s7.wav", "VoiceStudio librarian, page 1") + clips("voice", "grandpa-01-s7.wav", "VoiceStudio grandpa, page 1"))
friends = "".join(clips("maya1", f"{w}-{l}-s1.wav", f"{w} {l}") for w in ("amara", "mei", "dev", "theo") for l in ("hello", "goodnight"))
sfx = clips("sfx", "laugh_soft-0[0-2]_*.flac", "Laughter (new)") + clips("sfx", "chuckle-0[0-2]_*.flac", "Chuckle (new)") + clips("sfx", "paw_soft-0[0-2]_*.flac", "Soft paws (new)")
R.mkdir(parents=True, exist_ok=True)
open(R / "index.html", "w").write(f"""<!doctype html><meta charset=utf-8><title>James and the Biscuits: soundtrack versions</title>
<style>body{{font:16px/1.5 Georgia,serif;max-width:1240px;margin:2em auto;padding:0 1em;background:#fbf6e9;color:#3a281e}}
main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(600px,1fr));gap:1em}}section{{border:1px solid #d8c9a8;padding:.6em 1em;border-radius:6px}}
h2{{margin:.2em 0}}li{{margin:.3em 0}}audio{{vertical-align:middle;height:30px}}</style>
<h1>James and the Biscuits: soundtrack versions</h1>
<p>Machine-checked only (speech transcribed back with whisper, effects scored with CLAP, loudness measured). Nothing here has been heard by a person yet.</p>
<main>{''.join(rows)}</main><h2>Voices</h2>{voices}<h2>The friends</h2>{friends}<h2>New effect takes</h2>{sfx}""")
print("wrote", R / "index.html", len(rows), "mixes")
