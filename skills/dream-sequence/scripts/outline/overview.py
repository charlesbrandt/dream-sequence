#!/usr/bin/env python3
"""A top-level overview of a long book: draft, check against the text, correct.

    overview.py --plan plan.json --out WORKDIR [--model claude-opus-5-6]

The plan is {"title", "source_note", "intro", "chunks": [{"label", "file",
"first", "last", "ask"}]}; each chunk is read whole. Uses headless Claude Code
(``claude -p``) with no tools. Writes WORKDIR/outline.md, about.md (a "Who's
who" only) and review.md. Answers are cached, so a rerun continues where it
stopped. Standard library only.

Footnotes and "EXPLANATION" commentary (Gutenberg's Riley layout) are left out
of what the model reads; line numbers stay those of the saved file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

DRAFT = """Below is {label} of "{title}", with line numbers. Make a top-level overview for a reader who finds the old
language hard and gets lost without a mental model of who is who and what leads to what. {ask}
Use only what the text says, and nothing you know from elsewhere. Plain modern English, present tense. Name the people
rather than using "he" or "she" where it could be unclear. Say when something is a tale told by a character, and do not
report a character's lie as fact. Give each scene the line range it covers.
Answer with JSON only:
{{"parts":[{{"title":"","gist":"one sentence","scenes":[{{"title":"","gist":"one sentence","first":0,"last":0,
"retelling":"2 to 4 sentences, at most 70 words"}}]}}]}}

{text}"""

CHECK = """Check this overview against the text it was made from. List every statement the text does not support or gets
wrong (who did what to whom, names, relationships, order, a lie or told tale reported as fact, outside knowledge), every
wrong line range, and any story or turn of events that a reader would need and that is absent. Brevity is not a fault.
Each problem needs a short exact quotation from the text that shows it. If there is nothing, answer with an empty list.
Answer with JSON only: {{"problems":[{{"where":"scene title","what":"","quote":""}}]}}

OVERVIEW:
{draft}

TEXT:
{text}"""

FIX = """Correct this overview. A checker found the problems listed. Verify each against the text first; fix the real
ones, ignore mistaken ones, and change nothing else. Keep the same JSON shape and answer with JSON only.

PROBLEMS:
{problems}

OVERVIEW:
{draft}

TEXT:
{text}"""

WHO = """Here is part of an overview of "{title}". List every character it names or describes, including gods, animals
and unnamed people a reader has to keep track of. For each: "name" as the overview writes it; "also": other names the
overview uses for the same one (no pronouns, no descriptions that could mean someone else); "who": one short sentence,
from the overview only, to follow the name after a comma.
Answer with JSON only: {{"characters":[{{"name":"","also":[],"who":""}}]}}

{draft}"""


MERGE = """These who's-who entries were written one book at a time for "{title}". Under each name is every description
given for it, with the book. For each name, write one entry. If the descriptions are of one and the same, combine them
into one or two short sentences. If they are of different beings who share the name, say so and tell them apart by book:
"two different figures: in Book 8, ...; in Book 14, ...". Use only these descriptions.
Answer with JSON only: {{"entries":[{{"name":"","who":""}}]}}

{entries}"""


def parse_json(reply: str) -> dict:
    start = reply.find("{")
    if start < 0:
        raise ValueError(f"no JSON in reply: {reply[:200]!r}")
    return json.JSONDecoder().raw_decode(reply[start:])[0]


class Model:
    def __init__(self, name: str, cache: Path):
        self.name, self.cache = name, cache
        cache.mkdir(parents=True, exist_ok=True)

    def ask(self, prompt: str) -> dict:
        path = self.cache / f"{hashlib.sha256((self.name + prompt).encode()).hexdigest()[:16]}.json"
        if path.is_file():
            return json.loads(path.read_text())
        with tempfile.TemporaryDirectory() as work:
            done = subprocess.run(
                ["claude", "-p", "--model", self.name, "--effort", "medium", "--safe-mode", "--tools", "",
                 "--strict-mcp-config", "--no-session-persistence", "--system-prompt",
                 "You answer the request directly. You have no tools.", "--output-format", "json"],
                input=prompt, capture_output=True, text=True, timeout=3600, cwd=work)
        out = json.loads(done.stdout)
        if out.get("is_error"):
            raise SystemExit(f"model: {out.get('result', '')[:300]}")
        answer = parse_json(out["result"])
        path.write_text(json.dumps(answer))
        return answer


def numbered(path: Path, first: int, last: int) -> str:
    lines = path.read_text(encoding="utf-8-sig", errors="replace").split("\n")
    out, note, explanation = [], False, False
    for n in range(first, last + 1):
        line = lines[n - 1].rstrip()
        if line.startswith("    [Footnote"):
            note = True
        if line.strip() == "EXPLANATION.":
            explanation = True
        elif re.match(r"(FABLES? |BOOK THE )", line.strip()):
            explanation = False
        if not note and not explanation and line:
            out.append(f"{n} {line}")
        if note and line.endswith("]"):
            note = False
    return "\n".join(out)


def squash(text: str) -> str:
    return re.sub(r"[^a-z]+", "", text.lower())


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--plan", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--model", default="claude-opus-5-6")
    args = ap.parse_args(argv)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    model = Model(args.model, args.out / "cache")

    parts, review, people = [], [], {}
    for chunk in plan["chunks"]:
        text = numbered(args.plan.parent / chunk["file"], chunk["first"], chunk["last"])
        draft = model.ask(DRAFT.format(label=chunk["label"], title=plan["title"], ask=chunk["ask"], text=text))
        found = model.ask(CHECK.format(draft=json.dumps(draft), text=text))["problems"]
        plain = squash(re.sub(r"(?m)^\d+ ", "", text))
        real = [p for p in found if squash(p.get("quote", "")) and squash(p["quote"]) in plain]
        review += [f"{chunk['label']}, {p['where']}: {p['what']}" + ("" if p in real else " (quote not found; not applied)")
                   for p in found]
        if real:
            draft = model.ask(FIX.format(problems=json.dumps(real), draft=json.dumps(draft), text=text))
        for part in draft["parts"]:
            part["source"] = chunk["file"]
        parts += draft["parts"]
        for c in model.ask(WHO.format(title=plan["title"], draft=json.dumps(draft)))["characters"]:
            known = people.setdefault(c["name"], {"name": c["name"], "also": [], "said": []})
            known["also"] = sorted(set(known["also"]) | set(c.get("also", [])))
            known["said"].append((chunk["label"], c["who"]))
        print(f"{chunk['label']}: {len(found)} problems, {len(real)} applied", flush=True)

    # One popup per name: namesakes must be told apart, not silently merged.
    repeated = {n: c["said"] for n, c in people.items() if len(c["said"]) > 1}
    merged = {}
    names = list(repeated)
    for start in range(0, len(names), 60):
        entries = "\n".join(f"{n}\n" + "\n".join(f"  {label}: {who}" for label, who in repeated[n])
                            for n in names[start:start + 60])
        merged.update({e["name"]: e["who"] for e in model.ask(MERGE.format(title=plan["title"], entries=entries))["entries"]})
    for n, c in people.items():
        if n in repeated and n not in merged:
            review.append(f"who's who: '{n}' has several descriptions and was not merged; only the first is shown")
        c["who"] = merged.get(n, c["said"][0][1])

    # The renderer takes one source file per outline; a plan with several writes it per scene range.
    sources = list(dict.fromkeys(p["source"] for p in parts))
    out = [f"# {plan['title']}, in outline", "", plan["intro"], "", f"source: {sources[0]}", ""]
    for number, part in enumerate(parts, 1):
        out += [f"## {number}. {part['title']}", "", " ".join(part["gist"].split()), ""]
        for s in part["scenes"]:
            out += [f"### {s['title']}", "", " ".join(s["gist"].split()), ""]
            if part["source"] == sources[0]:
                out += [f"lines: {int(s['first'])}-{int(s['last'])}", ""]
            out += [" ".join(s["retelling"].split()), ""]
    body = "\n".join(out)

    claimed = [a for c in people.values() for a in c["also"]]
    who = ["## Who's who", "Everyone in the outline, in order of appearance.", ""]
    for c in people.values():
        # "The rivers" or "The hostage" would pop up on any later rivers or hostage.
        bare = re.sub(r"^[Tt]he ", "", c["name"])
        if bare != c["name"] and bare.islower() and sum(
                any(bare in s["retelling"] + s["gist"] for s in part["scenes"]) for part in parts) > 1:
            continue
        also = [a for a in c["also"] if a in body and a not in people and claimed.count(a) == 1]
        mark = f" <!-- also: {', '.join(also)} -->" if also else ""
        who.append(f"- **{c['name']}**, {c['who']}{mark}")

    (args.out / "outline.md").write_text(body, encoding="utf-8")
    (args.out / "about.md").write_text("\n".join(who) + "\n", encoding="utf-8")
    head = [f"# Review: {plan['title']}", "", f"Model: {args.model}. {len(parts)} parts. Checked by the same model;",
            "a clean list is not proof.", ""]
    (args.out / "review.md").write_text("\n".join(head + [f"- {r}" for r in review]) + "\n", encoding="utf-8")
    print(f"wrote {args.out}/outline.md, {len(people)} characters")


if __name__ == "__main__":
    main()
