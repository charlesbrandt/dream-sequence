#!/usr/bin/env python3
"""Build a picture-book page from a project's render ledger and captions.

    build.py <project>                     # newest complete still per frame, per model
    build.py <project> --subtitle "..." --open

Example to adapt. Reads <project>/renders/manifest.jsonl, <project>/README.md (first
line is the title) and <project>/book/captions.md (one "## <frame-slug>" heading per
page, the text below it). Writes <project>/renders/book/index.html, which belongs in
.gitignore. The ledger travels between machines but the image files do not: a row
whose file is missing on this host is shown as a blank page saying so.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import socket
import webbrowser
from pathlib import Path

PROJECT = OUT = None  # set from the command line
MODEL_ORDER = ["flux1krea", "hidream", "flux1dev"]
MODEL_LABEL = {"flux1krea": "Flux Krea", "hidream": "HiDream", "flux1dev": "Flux Dev"}


def read_captions() -> tuple[dict[str, str], list[str]]:
    text = (PROJECT / "book" / "captions.md").read_text()
    caps, order = {}, []
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        slug, _, body = block.partition("\n")
        slug = slug.strip()
        order.append(slug)
        caps[slug] = " ".join(body.split())
    return caps, order


def inline_md(s: str) -> str:
    s = html.escape(s, quote=False)
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)


def read_ledger() -> dict[tuple[str, str], dict]:
    """Newest complete image per (slug, model); duplicates and disorder tolerated."""
    best: dict[tuple[str, str], dict] = {}
    path = PROJECT / "renders" / "manifest.jsonl"
    if not path.exists():
        return best
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("kind") != "image" or row.get("status") != "complete":
            continue
        key = (row["slug"], row["model"])
        row["_local"] = (PROJECT / row["path"]).exists()
        cur = best.get(key)
        # Prefer a file this host actually has, then the newest.
        if cur is None or (row["_local"], row.get("ts", "")) > (cur["_local"], cur.get("ts", "")):
            best[key] = row
    return best


def title_from_readme() -> str:
    first = (PROJECT / "README.md").read_text().splitlines()[0]
    return first.lstrip("# ").strip()


def build(subtitle: str) -> tuple[Path, list[str], int, int]:
    caps, order = read_captions()
    ledger = read_ledger()
    models = [m for m in MODEL_ORDER if any(k[1] == m for k in ledger)]
    models += sorted({k[1] for k in ledger} - set(models))
    host = socket.gethostname()
    have = missing = 0

    pages = []
    for i, slug in enumerate(order, 1):
        figs = []
        for m in models:
            row = ledger.get((slug, m))
            if row and row["_local"]:
                have += 1
                src = html.escape("../../" + row["path"])
                figs.append(f'<img data-model="{m}" src="{src}" alt="" loading="lazy">')
            else:
                if row:
                    missing += 1
                why = (f"rendered, but the file is not on {host}" if row
                       else "not rendered yet")
                figs.append(f'<div class="blank" data-model="{m}">{html.escape(why)}</div>')
        if not figs:
            figs.append('<div class="blank">not rendered yet</div>')
        pages.append(f"""
  <section class="page">
    <div class="pic">{''.join(figs)}</div>
    <p class="text">{inline_md(caps[slug])}</p>
    <div class="folio">{i}</div>
  </section>""")

    toggles = "".join(
        f'<button data-model="{m}">{html.escape(MODEL_LABEL.get(m, m))}</button>'
        for m in models)
    title = html.escape(title_from_readme())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(TEMPLATE.replace("{{title}}", title)
                   .replace("{{subtitle}}", html.escape(subtitle))
                   .replace("{{toggles}}", toggles)
                   .replace("{{first}}", models[0] if models else "")
                   .replace("{{pages}}", "".join(pages)))
    return OUT, models, have, missing


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{title}}</title>
<style>
  :root {
    --paper: #f7efdf; --ink: #3b2a20; --soft: #8a6a52; --accent: #c98b4e;
  }
  * { box-sizing: border-box; }
  html { background: #e9dcc3; }
  body {
    margin: 0; color: var(--ink);
    font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif;
  }
  .bar {
    position: sticky; top: 0; z-index: 2; display: flex; gap: .5rem;
    justify-content: center; padding: .6rem; background: rgba(233,220,195,.92);
    backdrop-filter: blur(4px); font-family: system-ui, sans-serif; font-size: .85rem;
  }
  .bar button {
    border: 1px solid var(--soft); background: transparent; color: var(--ink);
    border-radius: 999px; padding: .3rem .9rem; cursor: pointer; font: inherit;
  }
  .bar button[aria-pressed="true"] { background: var(--ink); color: var(--paper); border-color: var(--ink); }
  .cover, .page {
    max-width: 980px; margin: 2.5rem auto; background: var(--paper);
    padding: clamp(1.2rem, 4vw, 3rem); border-radius: 4px;
    box-shadow: 0 1px 2px rgba(59,42,32,.15), 0 12px 30px rgba(59,42,32,.12);
    position: relative;
  }
  .cover { text-align: center; padding-block: clamp(3rem, 10vw, 7rem); }
  .cover h1 { font-size: clamp(2.2rem, 6vw, 4rem); margin: 0 0 1rem; font-weight: normal; letter-spacing: .01em; }
  .cover p { color: var(--soft); font-style: italic; margin: 0; font-size: 1.2rem; }
  .cover .crumb { color: var(--accent); font-size: 1.6rem; margin-top: 2rem; }
  .pic { aspect-ratio: 3 / 2; position: relative; }
  .pic > * { position: absolute; inset: 0; width: 100%; height: 100%; display: none; }
  .pic img { object-fit: cover; border-radius: 2px; }
  .pic .blank {
    align-items: center; justify-content: center; text-align: center;
    border: 2px dashed #d8c6a6; color: var(--soft); font-style: italic;
  }
  .pic > .on { display: flex; }
  .pic > img.on { display: block; }
  .text {
    font-size: clamp(1.25rem, 2.4vw, 1.65rem); line-height: 1.55;
    max-width: 34em; margin: 1.8rem auto .4rem; text-align: center; text-wrap: pretty;
  }
  .folio { text-align: center; color: var(--soft); font-size: .9rem; margin-top: 1rem; }
  .end { text-align: center; font-style: italic; color: var(--soft); margin: 3rem 0 5rem; font-size: 1.3rem; }
  @media print {
    html { background: none; } .bar { display: none; }
    .cover, .page { box-shadow: none; margin: 0; page-break-after: always; }
  }
</style>
</head>
<body>
<nav class="bar" aria-label="Illustration set">{{toggles}}</nav>
<section class="cover">
  <h1>{{title}}</h1>
  <p>{{subtitle}}</p>
  <div class="crumb">&#10047;</div>
</section>
{{pages}}
<p class="end">The End</p>
<script>
  const buttons = document.querySelectorAll('.bar button');
  function show(model) {
    document.body.dataset.model = model;
    buttons.forEach(b => b.setAttribute('aria-pressed', b.dataset.model === model));
    document.querySelectorAll('.pic > *').forEach(el =>
      el.classList.toggle('on', el.dataset.model === model || !el.dataset.model));
    try { localStorage.setItem('picture-book-model', model); } catch (e) {}
  }
  buttons.forEach(b => b.addEventListener('click', () => show(b.dataset.model)));
  let start = '{{first}}';
  try { start = localStorage.getItem('picture-book-model') || start; } catch (e) {}
  if (![...buttons].some(b => b.dataset.model === start)) start = '{{first}}';
  show(start);
  if (buttons.length < 2) document.querySelector('.bar').style.display = 'none';
</script>
</body>
</html>
"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("project", type=Path)
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--open", action="store_true", help="open the page in a browser")
    args = ap.parse_args()
    PROJECT = args.project.resolve()
    OUT = PROJECT / "renders" / "book" / "index.html"
    out, models, have, missing = build(args.subtitle)
    print(f"wrote {out}")
    print(f"  models: {', '.join(models) or 'none yet'} · {have} image(s) on this host"
          + (f" · {missing} rendered elsewhere" if missing else ""))
    if args.open:
        webbrowser.open(out.as_uri())
