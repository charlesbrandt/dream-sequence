#!/usr/bin/env python3
"""A video of people in, one motion file per person out.

    mocap.py run <video> <outdir> [--people 4] [--fov DEG] [--no-hands] [--keep-height] [--pitch DEG]
                                  [--no-feet] [--submit]

Writes outdir/person-NN.bvh and .glb (one per person, in one shared space, floor
at z=0), outdir/motions.json (who is on screen when, and any warnings) and
outdir/capture/overlay.mp4 to check the capture against the footage. Rerunning
the same command resumes: a finished capture is not repeated.

The capture needs a GPU running ComfyUI with SAM 3.1 and SAM 3D Body; the rest
needs ffmpeg and Blender here. Settings (~/.config/dreams/config.yaml, or
DREAMS_<KEY> in the environment):

    comfyui_url     server used when no queue is configured
    mocap_queue     run the capture through a job queue on ssh_host, e.g.
                    "~/bin/gpu-q now {label} --"
    mocap_pueue     path of pueue on that host, to wait for the queued job
    mocap_purge     command on the capturing machine that deletes a run's files
                    from the ComfyUI server; {run} is replaced
    mocap_local_queue  what --submit puts in front of this command, e.g.
                    "local-q now {label} --"

Footage, and everything made from it, is private unless you know otherwise:
keep <outdir> in a gitignored folder.
"""
import argparse, hashlib, json, math, os, shlex, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from dreamkit import config  # noqa: E402

REMOTE_DIR = ".cache/dreams-mocap"
PHONE_LONG_FOV = 69.0  # degrees along the long side of a phone's main camera


def sh(cmd, **kw):
    print("+", " ".join(shlex.quote(str(c)) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def probe(video: Path) -> tuple[int, int]:
    """Width and height as displayed: a phone may store portrait video sideways with a rotation flag."""
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height:stream_side_data=rotation", "-of", "json", str(video)], text=True)
    stream = json.loads(out)["streams"][0]
    w, h = stream["width"], stream["height"]
    turn = next((d["rotation"] for d in stream.get("side_data_list", []) if "rotation" in d), 0)
    return (h, w) if round(float(turn) / 90) % 2 else (w, h)


def make_proxy(video: Path, proxy: Path) -> None:
    """Upright, 30 fps, long side at most 960, no audio and no metadata (GPS)."""
    scale = ("scale='if(gt(iw,ih),min(960,iw),-2)':'if(gt(iw,ih),-2,min(960,ih))',"
             "crop=trunc(iw/2)*2:trunc(ih/2)*2")
    sh(["ffmpeg", "-v", "error", "-y", "-i", video, "-an", "-map_metadata", "-1",
        "-vf", f"fps=30,{scale}", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", proxy])


def vertical_fov(width: int, height: int) -> float:
    if height >= width:
        return PHONE_LONG_FOV
    return math.degrees(2 * math.atan(math.tan(math.radians(PHONE_LONG_FOV) / 2) * height / width))


def capture_queued(proxy: Path, cap: Path, run: str, extra: list[str], max_min: int) -> None:
    host, pueue = config.get("ssh_host"), config.get("mocap_pueue") or "pueue"
    if not host:
        raise SystemExit("mocap_queue is set but ssh_host is not")
    label, remote = f"mocap-{run}", f"{REMOTE_DIR}/{run}"

    def ssh(command: str, **kw):
        return subprocess.run(["ssh", host, command], text=True, check=True, **kw)

    def jobs() -> list[tuple[int, str]]:
        data = json.loads(ssh(f"{pueue} status --json", capture_output=True).stdout)
        found = []
        for i, task in data["tasks"].items():
            if task.get("label") == label:
                status = task["status"]
                found.append((int(i), next(iter(status)) if isinstance(status, dict) else status))
        return sorted(found)

    pending = [i for i, state in jobs() if state != "Done"]
    if pending:
        job = pending[-1]
        print(f"job {job} ({label}) is already queued; waiting for it")
    else:
        ssh(f"mkdir -p {remote}/out")
        sh(["scp", "-q", HERE / "capture.py", f"{host}:{remote}/capture.py"])
        sh(["scp", "-q", proxy, f"{host}:{remote}/proxy.mp4"])
        purge = config.get("mocap_purge")
        args = ["capture.py", "proxy.mp4", "out", "--run", run, *extra, "--purge", purge]
        url = shlex.quote(config.get("mocap_remote_comfyui_url"))
        script = (f"#!/bin/sh\ncd \"$(dirname \"$0\")\" || exit 1\nrm -f exit\n"
                  f"COMFY_URL={url} python3 {' '.join(map(shlex.quote, args))} > log 2>&1\n"
                  f"code=$?\necho $code > exit\nexit $code\n")
        ssh(f"cat > {remote}/run.sh && chmod +x {remote}/run.sh", input=script)
        queue = config.get("mocap_queue").replace("{label}", label).replace("{max}", str(max_min))
        ssh(f"{queue} $HOME/{remote}/run.sh")
        job = jobs()[-1][0]
    print(f"waiting for job {job} on {host}", flush=True)
    while True:
        subprocess.run(["ssh", host, f"{pueue} wait {job}"])
        state = dict(jobs()).get(job)
        if state in (None, "Done"):
            break
        time.sleep(30)  # the connection dropped, or the queue restarted the job
    result = ssh(f"cat {remote}/exit 2>/dev/null || true", capture_output=True).stdout.strip()
    print(ssh(f"tail -n 30 {remote}/log 2>/dev/null || true", capture_output=True).stdout)
    if result != "0":
        raise SystemExit(f"capture job {job} did not finish (exit {result or 'none: killed or parked'}); "
                         f"see `pueue log {job}` on {host}. Rerun this command to queue it again.")
    sh(["scp", "-q", "-r", f"{host}:{remote}/out/.", cap])
    ssh(f"rm -rf {remote}")


def blender(script: str, *args, factory=True) -> None:
    cmd = ["blender", "--background", "--python-exit-code", "1", "--python", HERE / script, "--", *args]
    if factory:
        cmd.insert(2, "--factory-startup")
    if shutil.which("systemd-run") and os.environ.get("XDG_RUNTIME_DIR"):
        cmd = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=10G", *cmd]
    sh(cmd)


def identify(video_digest, people: int, fov: float, hands: bool | None, finished: str | None) -> tuple[list, str]:
    """capture.py's options and the id they give this video.

    Fingers are captured unless --no-hands. When neither --hands nor --no-hands is given, a finished
    capture made without them is reused: a rerun (to change --pitch, say) must not capture again.
    """
    def one(with_hands: bool):
        extra = ["--people", str(people), "--fov", f"{fov:.2f}"] + (["--hands"] if with_hands else [])
        digest = video_digest.copy()
        digest.update(" ".join(extra).encode())
        return extra, digest.hexdigest()[:12]

    if hands is None and finished == one(False)[1]:
        return one(False)
    return one(hands is not False)


def run(a) -> None:
    video, out = a.video.resolve(), a.outdir.resolve()
    if not video.is_file():
        raise SystemExit(f"no such video: {video}")
    if a.submit:
        queue = config.get("mocap_local_queue")
        if not queue:
            raise SystemExit("--submit needs mocap_local_queue in the settings")
        rest = [x for x in sys.argv[1:] if x != "--submit"]
        rest[rest.index(str(a.video))] = str(video)
        rest[rest.index(str(a.outdir))] = str(out)
        label = "mocap-" + hashlib.sha256(str(out).encode()).hexdigest()[:8]
        sh([*shlex.split(queue.replace("{label}", label)), sys.executable, Path(__file__).resolve(), *rest])
        return

    cap = out / "capture"
    cap.mkdir(parents=True, exist_ok=True)
    proxy = cap / "proxy.mp4"
    digest = hashlib.sha256()
    with video.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    fov = a.fov or vertical_fov(*probe(video))
    if not a.fov:
        w, h = probe(video)
        print(f"assuming a phone camera: vertical field of view {fov:.1f} deg ({w}x{h}); set --fov if known")
    stamp = cap / "run-id"
    finished = stamp.read_text() if (cap / "capture.json").is_file() and stamp.is_file() else None
    extra, run_id = identify(digest, a.people, fov, a.hands, finished)
    done = finished == run_id
    if not done:
        (cap / "capture.json").unlink(missing_ok=True)
        make_proxy(video, proxy)
        stamp.write_text(run_id)
        if config.get("mocap_queue"):
            capture_queued(proxy, cap, run_id, extra, a.max)
        else:
            env = dict(os.environ, COMFY_URL=config.get("comfyui_url"))
            sh([sys.executable, HERE / "capture.py", proxy, cap, "--run", run_id, *extra,
                "--purge", config.get("mocap_purge")], env=env)

    for old in out.glob("person-*"):
        old.unlink()
    blender("scene.py", cap, out, *(["--keep-height"] if a.keep_height else []),
            *([] if a.pitch is None else ["--pitch", a.pitch]))
    scene = json.loads((out / "scene.json").read_text())
    for person in scene["people"]:
        name = person["name"]
        level, pinned = out / f"{name}.scene.glb", out / f"{name}.glb"
        if a.no_feet:
            level.replace(pinned)
        else:
            blender("feet.py", level, pinned)
            level.unlink()
        blender("to_bvh.py", pinned, out / f"{name}.bvh")
        person["files"] = [f"{name}.bvh", f"{name}.glb"]
    (out / "scene.json").unlink()
    (out / "motions.json").write_text(json.dumps(scene, indent=1))
    print(f"\n{len(scene['people'])} motion file(s) in {out}")
    for w in scene["warnings"]:
        print("WARNING:", w)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="video -> motion files")
    r.add_argument("video", type=Path)
    r.add_argument("outdir", type=Path)
    r.add_argument("--people", type=int, default=4, choices=range(1, 17), metavar="1-16")
    r.add_argument("--fov", type=float, default=0.0, help="vertical field of view of the video, degrees")
    r.add_argument("--hands", action=argparse.BooleanOptionalAction,
                   help="finger refinement, on by default (stock ComfyUI needs a patch: Comfy-Org/ComfyUI#16963)")
    r.add_argument("--pitch", type=float, help="camera tilt, degrees downward, if known; else fitted")
    r.add_argument("--keep-height", action="store_true", help="keep jumps and stairs; no drift removal")
    r.add_argument("--no-feet", action="store_true", help="do not pin planted feet")
    r.add_argument("--max", type=int, default=60, help="queue time limit for the capture, minutes")
    r.add_argument("--submit", action="store_true", help="queue the whole run on this machine and return")
    r.set_defaults(func=run)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
