#!/usr/bin/env python3
"""Video -> one 3D body animation per person, on a ComfyUI server.

    capture.py <proxy.mp4> <outdir> --run ID [--people 4] [--fov 42] [--hands] [--purge CMD]

Standard library only, so it can be copied to the render host and run there.
COMFY_URL names the server (default http://127.0.0.1:8188). Feed it a
constant-30fps, upright proxy (mocap.py makes one).

Two passes. The first tracks people (SAM 3.1) and saves a small mask per slot and
frame, which says who is on screen when. The second runs SAM 3D Body and writes a
GLB for each slot that was ever filled; ComfyUI reuses the tracking from the first.

Writes outdir/slot-K.glb, outdir/overlay.mp4 and, last, outdir/capture.json.
--purge is a shell command run on exit, with {run} replaced by the run id, to
delete the footage and results the server keeps.
"""
import argparse, json, os, struct, subprocess, time, urllib.parse, urllib.request, zlib
from pathlib import Path

URL = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
MASK_SIZE = 128


def n(cls, **inputs):
    return {"class_type": cls, "inputs": inputs}


def png_has_white(data: bytes) -> bool:
    """True if any pixel of an 8-bit, non-interlaced PNG is at least half bright."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, head = 8, b"", None
    while pos < len(data):
        size, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + size]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            idat += chunk
        pos += 12 + size
    width, height, depth, colour, _, _, interlace = head
    if depth != 8 or interlace or colour not in (0, 2, 6):
        raise ValueError(f"unexpected PNG layout: depth {depth}, colour {colour}")
    bpp = {0: 1, 2: 3, 6: 4}[colour]
    stride = width * bpp
    raw = zlib.decompress(idat)
    prev = bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        kind, line = raw[start], bytearray(raw[start + 1:start + 1 + stride])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if kind == 1:
                line[i] = (line[i] + a) & 255
            elif kind == 2:
                line[i] = (line[i] + b) & 255
            elif kind == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        if any(line[i] >= 128 for i in range(0, stride, bpp)):
            return True
        prev = line
    return False


def upload(path: Path, name: str) -> str:
    reply = subprocess.check_output(
        ["curl", "-sf", "-F", f"image=@{path};filename={name}", "-F", "overwrite=true",
         f"{URL}/upload/image"])
    return json.loads(reply)["name"]


def run(workflow: dict, prompts: list) -> dict:
    req = urllib.request.Request(f"{URL}/prompt", json.dumps({"prompt": workflow}).encode(),
                                 {"Content-Type": "application/json"})
    try:
        pid = json.load(urllib.request.urlopen(req))["prompt_id"]
    except urllib.error.HTTPError as e:
        raise SystemExit(e.read().decode()[:4000])
    prompts.append(pid)
    print("queued", pid, flush=True)
    t0 = time.time()
    while True:
        history = json.load(urllib.request.urlopen(f"{URL}/history/{pid}"))
        if pid in history:
            break
        time.sleep(3)
    job = history[pid]
    if job["status"]["status_str"] != "success":
        err = next((d for t, d in job["status"]["messages"] if t == "execution_error"), {})
        raise SystemExit(f"{err.get('node_type')}: {err.get('exception_message')}")
    print(f"done in {time.time() - t0:.0f}s", flush=True)
    return job["outputs"]


def files(x):
    if isinstance(x, dict):
        if "filename" in x:
            yield x
        else:
            for v in x.values():
                yield from files(v)
    elif isinstance(x, list):
        for v in x:
            yield from files(v)


def fetch(entry: dict) -> bytes:
    q = urllib.parse.urlencode({"filename": entry["filename"], "subfolder": entry.get("subfolder", ""),
                                "type": entry.get("type", "output")})
    return urllib.request.urlopen(f"{URL}/view?{q}").read()


def tracking(video: str, people: int) -> dict:
    return {
        "1": n("LoadVideo", file=video),
        "2": n("GetVideoComponents", video=["1", 0]),
        "3": n("CheckpointLoaderSimple", ckpt_name="sam3.1_multiplex_fp16.safetensors"),
        "4": n("CLIPTextEncode", clip=["3", 1], text="person"),
        "5": n("SAM3_VideoTrack", images=["2", 0], model=["3", 0], conditioning=["4", 0],
               detection_threshold=0.5, max_objects=people, detect_interval=1),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--run", required=True, help="id used for every file name on the server")
    ap.add_argument("--people", type=int, default=4, help="most people to track (1-16)")
    ap.add_argument("--fov", type=float, default=0.0, help="vertical field of view, degrees")
    ap.add_argument("--hands", action="store_true", help="finger refinement (needs a patched server)")
    ap.add_argument("--min-frames", type=int, default=15, help="drop a track seen for fewer frames")
    ap.add_argument("--purge", default="", help="shell command that deletes this run from the server")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "capture.json").unlink(missing_ok=True)
    prompts: list = []
    try:
        capture(a, prompts)
    finally:
        cleanup(a, prompts)


def capture(a, prompts: list) -> None:
    video = upload(a.video, f"motion-{a.run}.mp4")
    wf = tracking(video, a.people)
    for k in range(a.people):
        wf[f"m{k}"] = n("SAM3_TrackToMask", track_data=["5", 0], object_indices=str(k))
        wf[f"i{k}"] = n("MaskToImage", mask=[f"m{k}", 0])
        wf[f"s{k}"] = n("ImageScale", image=[f"i{k}", 0], upscale_method="area",
                        width=MASK_SIZE, height=MASK_SIZE, crop="disabled")
        wf[f"w{k}"] = n("SaveImage", images=[f"s{k}", 0], filename_prefix=f"motion/{a.run}-mask{k}")
    outputs = run(wf, prompts)
    presence = {}
    for k in range(a.people):
        seen = [png_has_white(fetch(f)) for f in files(outputs[f"w{k}"])]
        if sum(seen) >= a.min_frames:
            presence[k] = seen
        elif any(seen):
            print(f"slot {k}: seen for only {sum(seen)} frames, dropped")
    if not presence:
        raise SystemExit("no person was tracked")
    print("people found:", len(presence), flush=True)
    if len(presence) == a.people:
        print(f"note: all {a.people} slots filled; raise --people if someone is missing")

    wf = tracking(video, a.people)
    wf |= {
        "6": n("SAM3DBody_Loader", model_file="sam_3d_body_dinov3_bf16.safetensors"),
        "7": n("SAM3DBody_Predict", sam3d_body_model=["6", 0], image=["2", 0], track_data=["5", 0],
               run_hand_refinement=a.hands, fov=a.fov, batch_size=16),
        "8": n("SAM3DBody_Smooth", mhr_pose_data=["7", 0], strength=1.0, method="savgol",
               window=7, rotation_threshold_degrees=30.0),
        "13": n("SAM3DBody_Render", pose_data=["8", 0], width=0, height=0, background=["2", 0],
                **{"render_style": "mesh", "render_style.shader": "default",
                   "render_style.opacity": 0.6, "render_style.person_palette_falloff": 0.6,
                   "render_style.region": "full_body"}),
        "14": n("CreateVideo", images=["13", 0], fps=30.0),
        "15": n("SaveVideo", video=["14", 0], filename_prefix=f"motion/{a.run}-overlay",
                **{"format": "auto", "format.codec": "auto"}),
    }
    for k in presence:
        # "absolute" keeps everyone in one camera space; "centered" would put each at the origin
        wf[f"b{k}"] = n("BuildPoseFile", pose_data=["8", 0], sam3d_body_model=["6", 0], fps=30.0,
                        camera_translation="absolute", track_index=k,
                        **{"format": "glb", "format.mesh_style": "body_mesh",
                           "format.mesh_style.bone_vis": "off",
                           "format.mesh_style.shader": "default",
                           "format.bone_smooth_window": 0})
        wf[f"g{k}"] = n("SaveGLB", mesh=[f"b{k}", 0], filename_prefix=f"motion/{a.run}-slot{k}")
    outputs = run(wf, prompts)
    for node, name in [(f"g{k}", f"slot-{k}.glb") for k in presence] + [("15", "overlay.mp4")]:
        found = list(files(outputs.get(node)))
        if not found:
            raise SystemExit(f"no file from the server for {name}")
        (a.out / name).write_bytes(fetch(found[0]))
    (a.out / "capture.json").write_text(json.dumps(
        {"fps": 30, "fov": a.fov, "hands": a.hands,
         "slots": {str(k): [int(v) for v in seen] for k, seen in presence.items()}}))


def cleanup(a, prompts: list) -> None:
    if prompts:
        try:
            urllib.request.urlopen(urllib.request.Request(
                f"{URL}/history", json.dumps({"delete": prompts}).encode(),
                {"Content-Type": "application/json"}))
        except OSError as e:
            print("could not delete the server's history entries:", e)
    if a.purge:
        if subprocess.run(a.purge.replace("{run}", a.run), shell=True).returncode:
            print("WARNING: the purge command failed; footage may remain on the server")
    else:
        print(f"WARNING: no purge command; the server still holds motion-{a.run}.mp4 and motion/{a.run}-*")


if __name__ == "__main__":
    main()
