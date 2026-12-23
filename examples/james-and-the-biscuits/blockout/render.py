#!/usr/bin/env python3
"""Render the blockout film.

  render.py                      all shots, joined into renders/blockout/james-blockout.mp4
  render.py --shot 06            one shot
  render.py --stills 0.5         one PNG per shot at that fraction of its length, plus a contact sheet
  render.py --shot 06 --pass depth   control pass (depth or line), for a video control model
"""
import argparse
import json
import multiprocessing
import re
import subprocess
import textwrap
import time

from PIL import Image, ImageDraw, ImageFont

from collide import Checker, summarise
from lib import BUILD, HERE, Assets, Stage
from shots import ALLOWED, SHOTS, prepare, variant

OUT = HERE.parent / "renders/blockout"
BINARY = HERE / "render/target/release/inkrender"
PAPER, TEXT = (251, 246, 233), (58, 40, 30)
BAND = 128
ENCODE = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p"]
FONT = next(p for p in ("/usr/share/fonts/truetype/ebgaramond/EBGaramond-Regular.ttf",
                        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
                        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf")
            if __import__("os").path.exists(p))


def need_renderer():
    if not BINARY.exists():
        raise SystemExit("renderer not built. In blockout/: cargo build --release --manifest-path render/Cargo.toml")


def captions():
    text = (HERE.parent / "book/captions.md").read_text()
    out = {}
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        slug, _, body = block.partition("\n")
        out[slug.strip()] = " ".join(body.split()).replace("*", "")
    return out


def card(path, size, text, pt, top):
    im = Image.new("RGB", size, PAPER)
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(FONT, pt)
    lines = textwrap.wrap(text, width=int(size[0] * 0.9 / (pt * 0.47)))
    y = (size[1] - len(lines) * pt * 1.35) / 2  # centred
    if top is not None:
        y = min(top, y)  # but a long caption moves up rather than running off the page
    for line in lines:
        d.text(((size[0] - d.textlength(line, font=font)) / 2, y), line, font=font, fill=TEXT)
        y += pt * 1.35
    im.save(path)


def check_shot(job):
    """Every frame of one shot through the overlap check."""
    slug, fps = job
    assets = Assets(build=False)
    prepare(assets, [slug])
    secs, fn = next((s, f) for name, s, f in SHOTS if name == slug)
    checker = Checker(assets.meshes, ALLOWED)
    hits = []
    for i in range(round(secs * fps)):
        st = Stage(assets)
        fn(st, i / fps)
        hits.append((i, checker.frame(st.solids())))
        checker.trim()
    return slug, summarise(hits)


def check(shots, fps):
    with multiprocessing.Pool(min(len(shots), 10)) as pool:
        found = dict(pool.map(check_shot, [(s[0], fps) for s in shots]))
    for slug, rows in found.items():
        print(f"{slug}: {len(rows) or 'no'} overlapping pair{'' if len(rows) == 1 else 's'}")
        for r in rows:
            f = sorted(r["frames"])
            print(f"    {r['a']}  x  {r['b']}: {r['depth'] * 100:.1f} cm, {len(f)} frames "
                  f"({f[0] / fps:.1f}-{f[-1] / fps:.1f} s), at {r['at']}")
    report = {slug: [dict(r, frames=sorted(r["frames"])) for r in rows] for slug, rows in found.items()}
    (OUT / "overlaps.json").write_text(json.dumps(report))
    return sum(len(rows) for rows in found.values())


def scene_text(assets, fn, times, w, h, mark=False):
    lines = [f"size {w} {h}"]
    for t in times:
        st = Stage(assets)
        c = fn(st, t)
        if mark:  # paint the colliding parts red
            for *_, i, j in Checker(assets.meshes, ALLOWED).frame(st.solids()):
                for k in (i, j):
                    part = st.lines[k].split()
                    part[3:7] = "0", "1.0", "0.0", "0.0"
                    st.lines[k] = " ".join(part)
        f = lambda *v: " ".join(f"{x:.5f}" for x in v)
        lines.append(f"cam {f(*c['eye'], *c['target'], c['fov'])}")
        lines.append(f"sun {f(*c['sun_dir'], *c['sun'])}")
        lines.append(f"amb {f(*c['amb'])}")
        lines.append(f"shadow {f(*c['shadow'])}")
        lines += [f"lamp {f(*p, *col, r)}" for p, col, r in c["lamps"]]
        lines += st.lines
        lines.append("end")
    return "\n".join(lines) + "\n"


def encode_shot(part, meshes, scene, size, n, fps, pass_, caption):
    """Draws a scene file and encodes it; the beauty pass gets the page text and fades."""
    w, h, band = size
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    if pass_ == "beauty":  # picture-book page: the picture, then the words under it
        page = part.parent / f".{part.stem}.caption.png"
        card(page, (w, band), caption, round(band * 0.23), band * 0.14)
        cmd += ["-loop", "1", "-framerate", str(fps), "-i", page, "-filter_complex",
                f"[0]pad={w}:{h + band}:0:0:color=0xfbf6e9[p];[p][1]overlay=0:{h}:shortest=1,"
                f"fade=in:0:10:color=0xfbf6e9,fade=out:{n - 10}:10:color=0xfbf6e9"]
    cmd += [*ENCODE, part]
    r = subprocess.Popen([BINARY, meshes, scene, "--pass", pass_], stdout=subprocess.PIPE)
    f = subprocess.run(cmd, stdin=r.stdout)
    r.stdout.close()
    if r.wait() or f.returncode:
        raise SystemExit(f"{part.name}: render failed")
    if pass_ == "beauty":
        page.unlink()


def title_card(w, h, fps):
    """Encodes the three-second title that opens the film. Returns its path."""
    band = round(BAND * w / 1152 / 2) * 2
    title = BUILD / "title.png"
    card(title, (w, h + band), "James and the Biscuits", round(w * 0.062), None)
    part = BUILD / "00-title.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(fps), "-i", title,
                    "-t", "3", "-vf", "fade=in:0:12:color=0xfbf6e9,fade=out:60:12:color=0xfbf6e9", *ENCODE, part], check=True)
    return part


def join(parts, final):
    listing = BUILD / "parts.txt"
    listing.write_text("".join(f"file '{p}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listing,
                    "-c", "copy", final], check=True)
    return final


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shot", help="slug prefix, e.g. 06")
    ap.add_argument("--stills", type=float)
    ap.add_argument("--pass", dest="pass_", default="beauty", choices=["beauty", "depth", "line"])
    ap.add_argument("--width", type=int, default=1152)
    ap.add_argument("--check", action="store_true", help="only run the overlap check")
    ap.add_argument("--no-check", action="store_true", help="render without checking")
    ap.add_argument("--mark", action="store_true", help="with --stills: colliding parts in red")
    ap.add_argument("--name", default="james-blockout", help="file name of the joined film")
    ap.add_argument("--fps", type=int, default=24)
    args = ap.parse_args()

    w, h = args.width, args.width * 2 // 3
    band = round(BAND * w / 1152 / 2) * 2
    if not args.check:
        need_renderer()
    OUT.mkdir(parents=True, exist_ok=True)
    shots = [s for s in SHOTS if not args.shot or s[0].startswith(args.shot)]
    if not shots:
        raise SystemExit(f"no shot matches {args.shot}")
    assets = Assets()
    prepare(assets, [s[0] for s in shots])
    assets.write(BUILD / "meshes.bin")
    caps = captions()

    if args.check or (args.stills is None and not args.no_check and args.pass_ == "beauty"):
        start = time.time()
        total = check(shots, args.fps)
        print(f"overlap check: {total} pairs, {time.time() - start:.0f}s")
        if args.check:
            raise SystemExit(1 if total else 0)

    if args.stills is not None:
        sheet = []
        for slug, secs, fn in shots:
            scene = BUILD / f"{slug}.scene"
            scene.write_text(scene_text(assets, fn, [secs * args.stills], w, h, args.mark))
            raw = subprocess.run([BINARY, BUILD / "meshes.bin", scene, "--pass", args.pass_],
                                 check=True, capture_output=True).stdout
            im = Image.frombytes("RGB", (w, h), raw)
            im.save(OUT / f"{slug}{variant(slug)}.{args.pass_}.png")
            sheet.append(im)
        if len(sheet) > 1:
            tw, th = w // 2, h // 2
            grid = Image.new("RGB", (tw * 2, th * ((len(sheet) + 1) // 2)), PAPER)
            for i, im in enumerate(sheet):
                grid.paste(im.resize((tw, th)), (i % 2 * tw, i // 2 * th))
            grid.save(OUT / "contact-sheet.png")
        return

    parts = []
    if not args.shot and args.pass_ == "beauty":
        parts.append(title_card(w, h, args.fps))

    for slug, secs, fn in shots:
        start = time.time()
        n = round(secs * args.fps)
        scene = BUILD / f"{slug}.scene"
        scene.write_text(scene_text(assets, fn, [i / args.fps for i in range(n)], w, h))
        suffix = "" if args.pass_ == "beauty" else f".{args.pass_}"
        part = OUT / f"{slug}{variant(slug)}{suffix}.mp4"
        encode_shot(part, BUILD / "meshes.bin", scene, (w, h, band), n, args.fps, args.pass_, caps[slug])
        parts.append(part)
        print(f"{slug}: {n} frames in {time.time() - start:.0f}s", flush=True)

    if not args.shot and args.pass_ == "beauty":
        print(join(parts, OUT / f"{args.name}.mp4"))


if __name__ == "__main__":
    main()
