#!/usr/bin/env python3
"""Draft a story outline and a who's-who from a saved text, with a local model.

    outline.py --source source/book.txt --lines 100-900 --out WORKDIR \\
               [--passages passages.yaml] [--url http://host:port/v1] [--model NAME]

Any OpenAI-compatible server works; the URL defaults to $GUFO_URL. Standard
library only. Writes to WORKDIR:

    outline.draft.md   the format the render page reads (parts, scenes, retelling)
    whos-who.draft.md  the "## Who's who" section for about.md
    review.md          what a person or a stronger model still has to check

Every model answer is cached in WORKDIR/cache, so a rerun after an interruption
continues where it stopped. Delete the cache to start over. The drafts are
drafts: nothing in them has been checked until someone reads it against the text.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path

SEGMENT = """Below is a story, one numbered line at a time. Cut it into an outline that follows the turns of the STORY
(a new goal, a new place, a reversal), ignoring the book's own chapters. Use 4 to 8 parts, each with 2 to 6 scenes.
Scenes are in order, do not overlap, and together cover lines {first} to {last}. Start and end a scene at paragraph
boundaries where you can. Titles are short and plain, with no numbering. A part's gist is one short sentence.
Answer with JSON only:
{{"parts":[{{"title":"","gist":"","scenes":[{{"title":"","first":0,"last":0}}]}}]}}

{text}"""

RETELL = """Retell one scene from "{story}" for a reader who finds the old language hard. Give the gist, not a
translation: keep what a reader needs to follow the story and leave out lists and ornament. Use only what the text
says; add no motives, feelings or details of your own, and nothing you know about the story from elsewhere.
Plain modern English, present tense. Use a name where "he" or "she" could be unclear, and pronouns otherwise.
When a character lies or tells a tale, say so ("she claims that ..."); do not narrate it as fact.
BEFORE and AFTER are there only so you know who is speaking and why the scene starts; do not retell them, except that
one clause may say what sets the scene off.
"gist" is one sentence. "retelling" is 2 to 5 sentences, at most 90 words.
Scene title: {title}
Answer with JSON only: {{"gist":"","retelling":""}}

BEFORE:
{before}

PASSAGE:
{text}

AFTER:
{after}"""

CHECK = """Compare the retelling with the passage it was made from. List each statement in the retelling that the passage
does not support or gets wrong (who did what to whom, numbers, order, names, a lie told as fact), and any event a reader
would need to follow the plot that is missing. The retelling is a short gist: leaving out detail is not a problem.
BEFORE is context the retelling may draw one clause from. Old spelling and wording are not errors. If there is nothing, answer with an empty list.
Answer with JSON only: {{"problems":["..."]}}

BEFORE:
{before}

PASSAGE:
{text}

RETELLING:
{retelling}"""

WHO = """Here is an outline of a story. Make a glossary of every character in it, including gods, animals, objects that
speak or act, and unnamed people and groups ("the sisters", "the ferryman"). Put them in groups a reader would find
useful, in order of appearance. For each give:
  "name": as the outline writes it, in full;
  "also": other names or titles the outline uses for the same character, matching case. Not pronouns, and not
          descriptions that could mean someone else at another point ("husband", "the girl", "the beast"). Usually
          this list is empty or has one or two entries;
  "who": one or two short sentences saying who this is, to follow the name after a comma.
Use only what the outline says.
Answer with JSON only: {{"groups":[{{"title":"","characters":[{{"name":"","also":[],"who":""}}]}}]}}

OUTLINE:
{text}"""


def parse_json(reply: str) -> dict:
    """The first JSON object in a reply that may carry a code fence or a preamble."""
    start = reply.find("{")
    if start < 0:
        raise ValueError(f"no JSON in reply: {reply[:200]!r}")
    return json.JSONDecoder().raw_decode(reply[start:])[0]


class Model:
    def __init__(self, url: str, name: str, cache: Path):
        self.url, self.name, self.cache = url.rstrip("/"), name, cache
        cache.mkdir(parents=True, exist_ok=True)

    def ask(self, prompt: str, effort: str = "low", tokens: int = 8000) -> dict:
        path = self.cache / f"{hashlib.sha256((self.name + prompt).encode()).hexdigest()[:16]}.json"
        if path.is_file():
            return json.loads(path.read_text())
        base = self.url if self.url.endswith("/v1") else self.url + "/v1"
        body = {"model": self.name, "messages": [{"role": "user", "content": prompt}],
                "max_tokens": tokens, "temperature": 0.3, "reasoning_effort": effort}
        error = None
        for _ in range(3):
            request = urllib.request.Request(base + "/chat/completions", json.dumps(body).encode(),
                                             {"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=900) as response:
                choice = json.load(response)["choices"][0]
            try:
                answer = parse_json(choice["message"].get("content") or "")
            except ValueError as exc:
                error = f"{exc} (finish_reason {choice.get('finish_reason')})"
                body["max_tokens"] = tokens = tokens * 2
                continue
            path.write_text(json.dumps(answer))
            return answer
        raise SystemExit(f"no usable answer: {error}")


def scene_frames(passages: Path | None) -> dict[str, list[int]]:
    """frame slug -> its first line range, read from a passages.yaml without a YAML library."""
    if not passages or not passages.is_file():
        return {}
    found = re.findall(r"^\s+([\w.-]+):\s*\[\[?\s*(\d+)\s*,\s*(\d+)",
                       passages.read_text(encoding="utf-8").partition("frames:")[2], flags=re.M)
    return {slug: [int(a), int(b)] for slug, a, b in found}


def place_frames(scenes: list[dict], frames: dict[str, list[int]]) -> None:
    """Each frame goes to the scene that shares the most lines with it."""
    for slug, (first, last) in frames.items():
        shared = [min(last, s["last"]) - max(first, s["first"]) for s in scenes]
        if shared and max(shared) >= 0:
            scenes[shared.index(max(shared))].setdefault("frames", []).append(slug)


def range_problems(scenes: list[dict], first: int, last: int) -> list[str]:
    out, reached = [], first - 1
    for s in scenes:
        if s["first"] > s["last"] or s["first"] < first or s["last"] > last:
            out.append(f"scene '{s['title']}' has a bad range {s['first']}-{s['last']}")
        if s["first"] > reached + 4:
            out.append(f"lines {reached + 1}-{s['first'] - 1} are in no scene")
        if s["first"] < reached - 3:
            out.append(f"scene '{s['title']}' overlaps the one before")
        reached = max(reached, s["last"])
    if reached < last - 4:
        out.append(f"lines {reached + 1}-{last} are in no scene")
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--lines", required=True, help="first-last line of the tale, 1-based")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--story", help="title, default the source file name")
    ap.add_argument("--source-as", help="source path to write in the outline, default --source")
    ap.add_argument("--passages", type=Path, help="passages.yaml, to put frames in their scenes")
    ap.add_argument("--url", default=os.environ.get("GUFO_URL"))
    ap.add_argument("--model", default=os.environ.get("GUFO_SERVED_NAME", "qwen4"))
    args = ap.parse_args(argv)
    if not args.url:
        ap.error("no server: give --url or set GUFO_URL")

    lines = args.source.read_text(encoding="utf-8-sig", errors="replace").split("\n")
    first, last = (int(n) for n in args.lines.split("-"))
    story = args.story or args.source.stem
    model = Model(args.url, args.model, args.out / "cache")

    def passage(a: int, b: int) -> str:
        return "\n".join(line.rstrip() for line in lines[a - 1:b])

    numbered = "\n".join(f"{n} {lines[n - 1].rstrip()}" for n in range(first, last + 1))
    parts = model.ask(SEGMENT.format(first=first, last=last, text=numbered), "medium", 16000)["parts"]
    scenes = [s for part in parts for s in part["scenes"]]
    for s in scenes:
        s["first"], s["last"] = int(s["first"]), int(s["last"])
    review = range_problems(scenes, first, last)
    place_frames(scenes, scene_frames(args.passages))

    for i, s in enumerate(scenes, 1):
        text = passage(s["first"], s["last"])
        before = passage(max(first, s["first"] - 8), s["first"] - 1)
        after = passage(s["last"] + 1, min(last, s["last"] + 4))
        s.update(model.ask(RETELL.format(story=story, title=s["title"], before=before, text=text, after=after)))
        found = model.ask(CHECK.format(before=before, text=text, retelling=s["retelling"]), "medium")["problems"]
        review += [f"{s['title']} (lines {s['first']}-{s['last']}): {p}" for p in found]
        print(f"scene {i}/{len(scenes)} done", flush=True)

    out = ["# The story, in outline", "",
           "A plain retelling made from the text, cut where the story turns rather than by book or chapter. "
           "It gives the gist and drops some detail; the original is under each scene.", "",
           f"source: {args.source_as or args.source}", ""]
    for n, part in enumerate(parts, 1):
        out += [f"## {n}. {part['title']}", "", part["gist"], ""]
        for s in part["scenes"]:
            out += [f"### {s['title']}", "", " ".join(s["gist"].split()), "", f"lines: {s['first']}-{s['last']}"]
            if s.get("frames"):
                out.append("frames: " + ", ".join(s["frames"]))
            out += ["", " ".join(s["retelling"].split()), ""]
    outline = "\n".join(out)

    who = ["## Who's who", "Everyone in the outline, roughly in order of appearance.", ""]
    seen_text = outline.partition("source:")[2]
    groups = model.ask(WHO.format(text=outline), "medium", 16000)["groups"]
    claimed = [a for g in groups for c in g["characters"] for a in c.get("also", [])]
    for group in groups:
        who += [f"**{group['title']}**", ""]
        for c in group["characters"]:
            also = [a for a in c.get("also", []) if a in seen_text and a != c["name"] and claimed.count(a) == 1]
            bare = re.sub(r"^[Tt]he ", "", c["name"])
            if bare not in seen_text and not also:
                review.append(f"who's who: '{c['name']}' is never written that way in the outline")
            mark = f" <!-- also: {', '.join(also)} -->" if also else ""
            who.append(f"- **{c['name']}**, {c['who']}{mark}")
        who.append("")

    (args.out / "outline.draft.md").write_text(outline, encoding="utf-8")
    (args.out / "whos-who.draft.md").write_text("\n".join(who), encoding="utf-8")
    head = [f"# Review: {story}", "", f"Model: {args.model}. {len(parts)} parts, {len(scenes)} scenes.",
            "These are the model's own checks. A clean list is not proof the retelling is right.", ""]
    (args.out / "review.md").write_text("\n".join(head + [f"- {p}" for p in review]) + "\n", encoding="utf-8")
    print(f"{len(review)} items to review in {args.out / 'review.md'}")


if __name__ == "__main__":
    main()
