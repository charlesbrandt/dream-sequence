"""``renders/index.html``: every frame of a project beside every take of it.

Rebuilt from the manifest after each render run, so there is always one page to
look at. It lives under the gitignored ``renders/`` with relative paths, so
copying that folder to another host carries a working page with it.
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from . import frames, jobs, yamlio

NAME = "index.html"
SUMMARY = "summary.md"
LESSONS = "lessons.md"
ABOUT = "about.md"
PASSAGES = "passages.yaml"
OUTLINE = "outline.md"

_STYLE = """
body{font:15px/1.45 system-ui,sans-serif;margin:2rem auto;max-width:1400px;padding:0 1rem;
     background:#161618;color:#e8e6e3}
a{color:#9cc4ff}
h2{margin:2.5rem 0 .3rem;font-size:1.1rem}
.scene{max-width:75ch;color:#b9b6b0;margin:.2rem 0 .8rem}
.takes{display:flex;flex-wrap:wrap;gap:1rem}
figure{margin:0;width:420px;max-width:100%}
img,video{width:100%;border-radius:4px;display:block}
figcaption{font-size:.8rem;color:#98958f;margin-top:.25rem}
.summary{max-width:75ch;font-size:1.05rem}
.card{display:flex;flex-wrap:wrap;gap:1.2rem;margin:1.8rem 0}
.card img{width:360px}
.card div{flex:1;min-width:280px}
.prose{max-width:75ch}
.prose h3{font-size:1rem;margin:1.2rem 0 .2rem}
details{max-width:80ch;margin:.6rem 0}
summary{cursor:pointer;color:#9cc4ff}
section.prose,details.section{margin:2rem 0}
details.section>summary{font-size:1.1rem}
.text{white-space:pre-wrap;font:16px/1.55 Georgia,serif;border-left:2px solid #444;
      padding-left:1rem;margin:.6rem 0;color:#d6d3cd}
.outline{max-width:900px}
.outline details{max-width:none;margin:0}
.outline .part{border-top:1px solid #333;padding:.7rem 0}
.outline .scene-beat{margin:.3rem 0 .3rem 1.4rem}
.outline summary{color:#e8e6e3}
.outline .gist{display:block;margin-left:1.1rem;color:#b9b6b0;max-width:75ch}
.outline .body{margin:.4rem 0 1rem 1.1rem}
.outline .body p{max-width:70ch}
.outline figure{width:360px}
.outline .original summary{color:#9cc4ff}
.pics{float:right;display:flex;gap:4px;margin-left:1rem}
.pics img{width:96px}
.scene-beat::after{content:"";display:block;clear:both}
.who{border-bottom:1px dotted #8a8780;cursor:help}
#who-tip{position:fixed;z-index:1;max-width:min(34ch,calc(100vw - 2rem));background:#2a2a2e;border:1px solid #555;
         border-radius:6px;padding:.5rem .7rem;font-size:.9rem;box-shadow:0 4px 14px #0008}
.none{padding:2rem;border:1px dashed #555;border-radius:4px;color:#98958f}
"""


def _when(ts: str) -> str:
    try:
        return datetime.fromisoformat(ts).astimezone().strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return str(ts or "")


def _take(project: Path, row: dict) -> str:
    rel = str(row.get("path") or "")
    caption = " · ".join(str(part) for part in (
        row.get("model"), _when(row.get("ts")), row.get("phase"),
        f"seed {row.get('seed')}", f"prompt {str(row.get('prompt_sha') or '')[:7]}") if part)
    if not (project / rel).is_file():
        media = f'<div class="none">not on this host: {html.escape(rel)}</div>'
    else:
        src = html.escape(quote(rel.removeprefix("renders/")))
        kind = row.get("kind")
        if kind == "video":
            media = f'<video src="{src}" controls preload="metadata"></video>'
        elif kind == "audio":
            media = f'<audio src="{src}" controls preload="none"></audio>'
        else:
            media = f'<a href="{src}"><img src="{src}" loading="lazy" alt=""></a>'
    return f"<figure>{media}<figcaption>{html.escape(caption)}</figcaption></figure>"


def summary(project: Path) -> list[str]:
    """What the piece is about, as paragraphs: ``summary.md``, else the README opening."""
    for name, limit in ((SUMMARY, None), ("README.md", 2)):
        path = project / name
        if path.is_file():
            blocks = path.read_text(encoding="utf-8").split("\n\n")
            paragraphs = [" ".join(b.split()) for b in blocks
                          if b.strip() and not b.lstrip().startswith(("#", ">", "-", "|", "*"))]
            if paragraphs:
                return paragraphs[:limit]
    return []


def _summary_html(project: Path) -> str:
    return "".join(f'<p class="summary">{html.escape(p)}</p>' for p in summary(project))


def _inline(text: str) -> str:
    out = html.escape(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", out)


def _markdown(text: str) -> str:
    """Headings, bullets, paragraphs and emphasis: all these project notes use."""
    out: list[str] = []
    for block in re.split(r"\n\s*\n|\n(?=#)|(?<=\n)(?=- )", text):
        block = block.strip()
        if not block:
            continue
        if block.startswith("#"):
            head, _, rest = block.partition("\n")
            out.append(f"<h3>{_inline(head.lstrip('# '))}</h3>")
            if rest.strip():
                out.append(_markdown(rest))
        elif block.startswith("- "):
            out.append(f"<ul><li>{_inline(' '.join(block[2:].split()))}</li></ul>")
        else:
            out.append(f"<p>{_inline(' '.join(block.split()))}</p>")
    return "".join(out).replace("</ul><ul>", "")


def _section(project: Path, name: str, heading: str) -> str:
    path = project / name
    if not path.is_file():
        return ""
    text = re.sub(r"\s*<!--.*?-->", "", path.read_text(encoding="utf-8"), flags=re.S)
    if text.startswith("# "):  # the page supplies its own heading
        text = text.partition("\n")[2]
    return (f'<details class="section prose" open><summary>{heading}</summary>'
            f"{_markdown(text)}</details>")


class Passages:
    """``passages.yaml``: which lines of a saved source go with the whole tale and each frame.

    ::

        source: source/book.txt
        tale: [100, 900]          # 1-based, inclusive
        frames:
          010-a-door: [100, 130]  # or several: [[100, 130], [400, 410]]
    """

    def __init__(self, project: Path):
        self.project = project.resolve()
        self.data: dict = {}
        self.lines: dict[str, list[str]] = {}
        path = project / PASSAGES
        if path.is_file():
            try:
                self.data = yamlio.load(path) or {}
            except Exception:  # noqa: BLE001 -- a bad file only costs the text
                self.data = {}

    def _read(self, source: str) -> list[str]:
        if source not in self.lines:
            path = (self.project / source).resolve()
            inside = path.is_relative_to(self.project) and path.is_file()
            self.lines[source] = (path.read_text(encoding="utf-8-sig", errors="replace")
                                  .split("\n") if source and inside else [])
        return self.lines[source]

    def html(self, spec, label: str) -> str:
        """An expander with the text of *spec*, or nothing if it names no lines."""
        source = str(self.data.get("source") or "")
        if isinstance(spec, dict):
            source, spec = str(spec.get("source") or source), spec.get("lines")
        if not spec:
            return ""
        lines = self._read(source)
        parts, cited = [], []
        try:
            for first, last in (spec if isinstance(spec[0], list) else [spec]):
                chunk = "\n".join(ln.rstrip() for ln in lines[int(first) - 1:int(last)])
                chunk = re.sub(r"\n{3,}", "\n\n", chunk).strip("\n")
                if chunk:
                    parts.append(f'<div class="text">{html.escape(chunk)}</div>')
                    cited.append(f"{first}–{last}")
        except (TypeError, ValueError, IndexError):
            return ""
        if not parts:
            return ""
        where = html.escape(f"{source}, lines {', '.join(cited)}")
        return (f"<details><summary>{label}</summary>{''.join(parts)}"
                f"<figcaption>{where}, as saved; scanned texts carry recognition errors</figcaption></details>")


def _outline(text: str) -> tuple[str, str, list[dict]]:
    """``outline.md``: an intro, the source path, and parts (``##``) holding scenes (``###``).

    Under a heading the first paragraph is the gist and the rest the retelling;
    ``lines: 10-20`` and ``frames: slug, slug`` tie a scene to the source and frames.
    """
    intro: list[str] = []
    source = ""
    parts: list[dict] = []
    node: dict | None = None
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if block.startswith("### ") and parts:
            node = {"title": block[4:], "paras": [], "lines": [], "frames": []}
            parts[-1]["scenes"].append(node)
        elif block.startswith("## "):
            node = {"title": block[3:], "paras": [], "scenes": []}
            parts.append(node)
        elif block.startswith("source:"):
            source = block.partition(":")[2].strip()
        elif node is not None and re.match(r"(lines|frames):", block):
            for line in block.split("\n"):
                key, _, value = line.partition(":")
                values = [v.strip() for v in value.split(",") if v.strip()]
                if key == "lines":
                    node["lines"] = [[int(n) for n in re.findall(r"\d+", v)][:2] for v in values]
                elif key == "frames":
                    node["frames"] = values
        elif block and not block.startswith("# "):
            (intro if node is None else node["paras"]).append(" ".join(block.split()))
    return " ".join(intro), source, parts


# One floating box for every name: hover, keyboard focus or tap. A tap on a name
# inside a <summary> must not also open or close the scene.
_WHO_SCRIPT = """<div id="who-tip" role="tooltip" hidden></div>
<script>
(()=>{const tip=document.getElementById('who-tip');let at=null;
const hide=()=>{tip.hidden=true;at=null};
const show=el=>{at=el;tip.textContent=el.dataset.who;tip.hidden=false;
 const r=el.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;
 tip.style.left=Math.max(8,Math.min(r.left,document.documentElement.clientWidth-w-8))+'px';
 tip.style.top=(r.bottom+h+8>innerHeight?r.top-h-6:r.bottom+6)+'px'};
document.querySelectorAll('.who').forEach(el=>{
 el.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse')show(el)});
 el.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse')hide()});
 el.addEventListener('focus',()=>show(el));el.addEventListener('blur',hide)});
document.addEventListener('click',e=>{const el=e.target.closest('.who');
 if(el){e.preventDefault();show(el)}else hide()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')hide()});
addEventListener('scroll',()=>{if(at)hide()},{passive:true})})();
</script>"""


class Glossary:
    """The "Who's who" list of ``about.md``, for marking names in the outline.

    Each bullet's bold names are matched as written (case matters, a leading
    "The" is optional); ``<!-- also: a, b -->`` on the bullet adds other wordings.
    """

    def __init__(self, project: Path):
        self.terms: dict[str, str] = {}
        path = project / ABOUT
        if not path.is_file():
            return
        section = re.search(r"^## Who's who\n(.*?)(?=^## |\Z)",
                            path.read_text(encoding="utf-8"), flags=re.M | re.S)
        for line in (section.group(1).split("\n") if section else []):
            if not line.startswith("- "):
                continue
            also = [a.strip() for found in re.findall(r"<!--\s*also:(.*?)-->", line)
                    for a in found.split(",")]
            entry = re.sub(r"<!--.*?-->|\*", "", line[2:]).strip()
            for name in re.findall(r"\*\*(.+?)\*\*", line) + also:
                for term in (name, re.sub(r"^[Tt]he ", "", name)):
                    if term:
                        self.terms.setdefault(html.escape(term), entry)
        longest = sorted(self.terms, key=len, reverse=True)
        self.pattern = re.compile(r"\b(?:%s)\b" % "|".join(map(re.escape, longest)))

    def mark(self, markup: str) -> str:
        """Wrap the first mention of each character in one run of text."""
        if not self.terms:
            return markup
        seen: set[str] = set()

        def wrap(match: re.Match) -> str:
            entry = self.terms[match.group()]
            if entry in seen:
                return match.group()
            seen.add(entry)
            return (f'<span class="who" tabindex="0" data-who="{html.escape(entry)}">'
                    f"{match.group()}</span>")

        # Odd pieces are tags, which are left alone.
        return "".join(piece if i % 2 else self.pattern.sub(wrap, piece)
                       for i, piece in enumerate(re.split(r"(<[^>]+>)", markup)))


def _outline_html(project: Path, passages: Passages, takes: dict) -> str:
    """The story as parts and scenes that open one level at a time, or nothing."""
    path = project / OUTLINE
    if not path.is_file():
        return ""
    intro, source, parts = _outline(path.read_text(encoding="utf-8"))
    who = Glossary(project)
    out = ['<section class="outline"><h2>The story</h2>', f'<p class="scene">{_inline(intro)}</p>']
    for part in parts:
        gist = who.mark(_inline(part["paras"][0])) if part["paras"] else ""
        out.append(f'<details class="part"><summary><strong>{_inline(part["title"])}</strong>'
                   f'<span class="gist">{gist}</span></summary>')
        for scene in part["scenes"]:
            gist = who.mark(_inline(scene["paras"][0])) if scene["paras"] else ""
            newest = []
            for slug in scene["frames"]:
                rows = [r for r in takes.get(slug, {}).values()
                        if r.get("kind") not in ("video", "audio")
                        and (project / str(r.get("path"))).is_file()]
                if rows:
                    newest.append(max(rows, key=lambda r: str(r.get("ts"))))
            thumbs = "".join(
                f'<img src="{html.escape(quote(str(r["path"]).removeprefix("renders/")))}" '
                'loading="lazy" alt="">' for r in newest)
            body = "".join(f"<p>{who.mark(_inline(p))}</p>" for p in scene["paras"][1:])
            body += '<div class="takes">' + "".join(_take(project, r) for r in newest) + "</div>"
            if newest:
                body += "<p>All takes: " + ", ".join(
                    f'<a href="#{html.escape(str(r["slug"]))}">{html.escape(str(r["slug"]))}</a>'
                    for r in newest) + "</p>"
            original = passages.html({"source": source, "lines": scene["lines"]}, "Original text")
            body += original.replace("<details>", '<details class="original">', 1)
            out.append(f'<details class="scene-beat"><summary><span class="pics">{thumbs}</span>'
                       f'{_inline(scene["title"])}<span class="gist">{gist}</span></summary>'
                       f'<div class="body">{body}</div></details>')
        out.append("</details>")
    out.append("</section>")
    if who.terms:
        out.append(_WHO_SCRIPT)
    return "".join(out)


def build_workspace(root: Path) -> Path:
    """Write ``<root>/index.html``: every project with a render, newest first.

    Only collections marked ``visibility: open`` are listed, so the page never
    names private work. It links into each project's own page.
    """
    cards = []
    for marker in sorted(root.glob("*/COLLECTION.yaml")):
        if str(yamlio.load(marker).get("visibility")) != "open":
            continue
        for page in sorted(marker.parent.glob(f"*/renders/{NAME}")):
            project = page.parent.parent
            rows = [r for r in jobs.read_records(page.parent / "manifest.jsonl")
                    if r.get("status") == "complete" and (project / str(r.get("path"))).is_file()]
            if not rows:
                continue
            latest = max(str(r.get("ts")) for r in rows)
            images = [r for r in rows if r.get("kind") not in ("video", "audio")]
            # The first frame's newest take stands for the project.
            cover = max((r for r in images
                         if r.get("slug") == min(str(i.get("slug")) for i in images)),
                        key=lambda r: str(r.get("ts")), default=None)
            base = quote(project.relative_to(root).as_posix())
            href = f"{base}/renders/{NAME}"
            try:
                title = yamlio.load(project / "state.yaml").get("title") or project.name
            except Exception:  # noqa: BLE001 -- a bad state file only costs the title
                title = project.name
            wanted = {p.stem for p in (project / "frames").glob("*.md")}
            done = len(wanted & {str(r.get("slug")) for r in rows})
            progress = ""
            if wanted:
                progress = (f" · all {done} frames rendered" if done == len(wanted)
                            else f" · {done} of {len(wanted)} frames rendered")
            picture = (f'<a href="{href}"><img src="{base}/{quote(str(cover["path"]))}" '
                       'loading="lazy" alt=""></a>') if cover else ""
            cards.append((latest, f'<section class="card">{picture}<div>'
                          f'<h2><a href="{href}">{html.escape(str(title))}</a></h2>'
                          f"<p>{html.escape(marker.parent.name)} · last render {_when(latest)}{progress}</p>"
                          f"{_summary_html(project)}</div></section>"))
    out = ["<!doctype html>", '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           "<title>dreams</title>", f"<style>{_STYLE}</style>", "<h1>Latest work</h1>"]
    out += [card for _, card in sorted(cards, reverse=True)]
    page = root / NAME
    page.write_text("\n".join(out) + "\n", encoding="utf-8")
    return page


def build(project: Path) -> Path:
    """Write ``renders/index.html`` for *project* and return its path.

    Frames come in file order, takes newest first. A slug that was rendered but
    no longer has a frame file is still listed, after the others.
    """
    renders = project / "renders"
    takes: dict[str, dict[str, dict]] = {}
    for row in jobs.read_records(renders / "manifest.jsonl"):
        if row.get("status") == "complete" and row.get("path") and row.get("slug"):
            # Keyed by path: the ledger may hold duplicate lines after a merge.
            takes.setdefault(str(row["slug"]), {})[str(row["path"])] = row

    scenes = {p.stem: frames.parse_md(p)[1] for p in sorted((project / "frames").glob("*.md"))}
    slugs = list(scenes) + sorted(set(takes) - set(scenes))

    passages = Passages(project)
    by_frame = passages.data.get("frames") or {}
    built = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    title = html.escape(project.name)
    outline = _outline_html(project, passages, takes)
    out = ["<!doctype html>", '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           f"<title>{title} renders</title>", f"<style>{_STYLE}</style>",
           '<p><a href="../../../index.html">all projects</a></p>',
           f"<h1>{title}</h1>", _summary_html(project),
           _section(project, LESSONS, "Lessons and takeaways"),
           _section(project, ABOUT, "About the book").replace(" open>", ">"),
           outline or passages.html(passages.data.get("tale"), "Read the whole story"),
           "<h2>All frames and takes</h2>" if outline else "",
           f"<p>{len(scenes)} frames, {sum(len(t) for t in takes.values())} takes. "
           f"Built {built}; newest take first.</p>"]
    for slug in slugs:
        lines = [ln for ln in scenes.get(slug, "").splitlines() if not ln.startswith("#")]
        out.append(f'<h2 id="{html.escape(slug)}">{html.escape(slug)}</h2>')
        out.append(f'<p class="scene">{html.escape(" ".join(lines).strip())}</p>')
        rows = sorted(takes.get(slug, {}).values(), key=lambda r: str(r.get("ts")), reverse=True)
        out.append('<div class="takes">'
                   + ("".join(_take(project, r) for r in rows)
                      or '<div class="none">not rendered yet</div>')
                   + "</div>")
        if not outline:  # the outline carries the text
            out.append(passages.html(by_frame.get(slug), "Read this part of the story"))

    renders.mkdir(parents=True, exist_ok=True)
    page = renders / NAME
    page.write_text("\n".join(out) + "\n", encoding="utf-8")
    return page
