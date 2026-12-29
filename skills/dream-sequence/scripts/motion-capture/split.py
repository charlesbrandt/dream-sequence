#!/usr/bin/env python3
"""Cut a video into single shots, ready for mocap.py.

    split.py <video> <outdir> [--list] [--threshold 0.3] [--at SEC ...] [--min 2] [--max SEC]

Finds hard cuts with ffmpeg and writes outdir/<name>-shot-NNN.mp4 (upright, no
audio, no metadata) plus outdir/<name>-shots.json with each shot's place in the
source. Look with --list first, which writes nothing.

    --threshold   0 to 1; lower finds more cuts, higher ignores flashes and fast motion
    --at          cut here as well, for what detection misses (the camera starts moving,
                  a dissolve); with --threshold 1 these are the only cuts
    --min         skip shots shorter than this many seconds
    --max         divide longer shots into equal parts no longer than this

It does not tell whether the camera moves or zooms within a shot: check that by
eye and trim with --at. Needs only ffmpeg. Keep <outdir> in a gitignored folder
unless the footage is public.
"""
import argparse, json, math, subprocess
from pathlib import Path


def info(video: Path) -> tuple[float, float]:
    """Duration in seconds and frames per second."""
    out = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=avg_frame_rate,duration:format=duration", "-of", "json", str(video)], text=True))
    stream = out["streams"][0]
    num, den = map(int, stream["avg_frame_rate"].split("/"))
    duration = stream.get("duration") or out["format"]["duration"]
    return float(duration), num / den if num and den else 30.0


def detect(video: Path, threshold: float) -> list[float]:
    """Times of the first frame after each cut."""
    out = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(video), "-an", "-vf",
         f"setpts=PTS-STARTPTS,select='gt(scene,{threshold})',metadata=print:file=-",
         "-f", "null", "-"], text=True)
    return [float(word.split(":", 1)[1]) for word in out.split() if word.startswith("pts_time:")]


def shots(cuts: list[float], duration: float, shortest: float, longest: float = 0.0) -> list[tuple[float, float]]:
    """(start, end) of each shot to keep."""
    edges = [0.0, *sorted({c for c in cuts if 0 < c < duration}), duration]
    kept = []
    for start, end in zip(edges, edges[1:]):
        if end - start < shortest:
            continue
        parts = math.ceil((end - start) / longest - 1e-6) if longest else 1
        step = (end - start) / parts
        kept += [(start + i * step, start + (i + 1) * step) for i in range(parts)]
    return kept


def export(video: Path, target: Path, start: float, end: float, fps: float) -> None:
    half = 0.5 / fps  # aim between frames, so rounding cannot take a frame from the next shot
    subprocess.run(
        ["ffmpeg", "-v", "error", "-n", "-ss", f"{max(start - half, 0):.6f}", "-i", str(video),
         "-t", f"{end - start - half:.6f}", "-an", "-map_metadata", "-1",
         "-vf", "setpts=PTS-STARTPTS,crop=trunc(iw/2)*2:trunc(ih/2)*2",
         "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", str(target)], check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("--list", action="store_true", help="print the shots and write nothing")
    ap.add_argument("--threshold", type=float, default=0.3)
    ap.add_argument("--at", type=float, action="append", default=[], metavar="SEC")
    ap.add_argument("--min", type=float, default=2.0, dest="shortest", metavar="SEC")
    ap.add_argument("--max", type=float, default=0.0, dest="longest", metavar="SEC")
    a = ap.parse_args()
    video = a.video.resolve()
    if not video.is_file():
        raise SystemExit(f"no such video: {video}")
    duration, fps = info(video)
    found = shots(detect(video, a.threshold) + a.at, duration, a.shortest, a.longest)
    for i, (start, end) in enumerate(found, 1):
        print(f"shot {i:03d}  {start:8.2f} - {end:8.2f}  ({end - start:.2f} s)")
    skipped = duration - sum(end - start for start, end in found)
    print(f"{len(found)} shot(s); {skipped:.2f} of {duration:.2f} s left out as shorter than {a.shortest} s")
    if a.list or not found:
        return
    a.outdir.mkdir(parents=True, exist_ok=True)
    index = a.outdir / f"{video.stem}-shots.json"
    names = [f"{video.stem}-shot-{i:03d}.mp4" for i in range(1, len(found) + 1)]
    taken = [n for n in [index.name, *names] if (a.outdir / n).exists()]
    if taken:
        raise SystemExit(f"{a.outdir} already has {taken[0]}; use an empty folder")
    for name, (start, end) in zip(names, found):
        export(video, a.outdir / name, start, end, fps)
    index.write_text(json.dumps(
        [{"file": n, "start": round(s, 3), "end": round(e, 3)} for n, (s, e) in zip(names, found)], indent=1))
    print(f"written to {a.outdir}")


if __name__ == "__main__":
    main()
