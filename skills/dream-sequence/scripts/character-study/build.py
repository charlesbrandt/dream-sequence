#!/usr/bin/env python3
"""Write index.html from every round-NN.py here. Re-run only when a round is added or its takes change.

Images are referenced by path, so ones still rendering appear on the next reload.
"""
import html, runpy
from pathlib import Path

here = Path(__file__).resolve().parent
sections = []
for script in sorted(here.glob("round-*.py"), reverse=True):
    r = runpy.run_path(str(script))
    cards = []
    for i, (name, prompt) in enumerate(r["TAKES"], 1):
        stem = f"{i:02d}-{name}"
        cards.append(f'''<figure>
  <div class="pic"><span>not rendered yet, reload in a bit</span>
    <img src="{script.stem}/{stem}.png" alt="{html.escape(name)}" onerror="this.remove()"></div>
  <figcaption><b>{i:02d}</b> {html.escape(name.replace("-", " "))}
    <details><summary>prompt</summary>{html.escape(prompt)}</details></figcaption>
</figure>''')
    intro = (r["__doc__"] or "").strip().splitlines()[0]
    sections.append(f'<h2>{script.stem.replace("-", " ")}</h2><p>{html.escape(intro)} '
                    f'Seed {r["SEED"]}.</p><div class="grid">{"".join(cards)}</div>')

page = '''<!doctype html><meta charset="utf-8"><title>__TITLE__</title>
<style>
body{background:#111013;color:#cfc8bd;font:15px/1.5 system-ui;margin:0 auto;padding:24px;max-width:1700px}
h1,h2{font-weight:500} h2{margin:40px 0 4px} p{margin:0 0 16px;color:#8d867c}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:18px}
figure{margin:0}
.pic{position:relative;aspect-ratio:896/1200;background:#1b1a1f;border-radius:6px;overflow:hidden;display:grid;place-items:center}
.pic span{color:#605b55;font-size:13px}
.pic img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;cursor:zoom-in}
figcaption{padding:6px 2px} b{color:#e0a94a;margin-right:6px}
details{font-size:12px;color:#8d867c} summary{cursor:pointer}
dialog{padding:0;border:0;background:none;max-width:none;max-height:none} dialog::backdrop{background:#000e}
dialog img{display:block;max-width:96vw;max-height:96vh;cursor:zoom-out}
</style>
<h1>__TITLE__</h1>
''' + "".join(sections) + '''
<dialog><img></dialog>
<script>
const d=document.querySelector('dialog'),big=d.querySelector('img'),all=()=>[...document.querySelectorAll('.pic img')];
let k=0;
const show=i=>{const a=all();k=(i+a.length)%a.length;big.src=a[k].src;if(!d.open)d.showModal()};
document.addEventListener('click',e=>{if(e.target.matches('.pic img'))show(all().indexOf(e.target));else if(d.open)d.close()});
document.addEventListener('keydown',e=>{if(!d.open)return;if(e.key=='ArrowRight')show(k+1);if(e.key=='ArrowLeft')show(k-1)});
</script>
'''
(here / "index.html").write_text(page.replace("__TITLE__", html.escape(here.name.replace("-", " "))))
print(here / "index.html")
