#!/usr/bin/env python3
"""Video -> 3D body motion with SAM 3D Body on a ComfyUI server.

    $S/sam3d.py <video.mp4> <name> [--fov 69] [--frames N] [--out renders/capture]

COMFY_URL names the server (default http://127.0.0.1:8188). It needs the SAM 3.1
and SAM 3D Body models; see the checkpoint names in the workflow below.
Writes <name>.bvh, <name>.glb (skinned MHR body) and <name>-overlay.mp4 to --out,
relative to where you run it. Feed it a constant-30fps, upright proxy of the footage.
The uploaded copy stays in ComfyUI's input folder; remove it when done.
The GLB's limb lengths are held constant over the clip; the overlay shows them as
estimated. The BVH is the server's own file (use to_bvh.py on the GLB instead).
"""
import argparse, json, subprocess, time, urllib.parse, urllib.request
from pathlib import Path

import os
from capture import fix_lengths
URL = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
ap = argparse.ArgumentParser()
ap.add_argument("video", type=Path)
ap.add_argument("name")
ap.add_argument("--fov", type=float, default=69.0, help="vertical FoV, degrees")
ap.add_argument("--frames", type=int, default=0, help="only the first N frames")
ap.add_argument("--hands", action=argparse.BooleanOptionalAction, default=True,
                help="finger refinement, on by default; stock ComfyUI needs a patch (Comfy-Org/ComfyUI#16963)")
ap.add_argument("--out", type=Path, default=Path("renders/capture"))
a = ap.parse_args()
out = a.out
out.mkdir(parents=True, exist_ok=True)

src = a.video
if a.frames:
    src = out / f"{a.name}-in.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-frames:v", str(a.frames),
                    "-c:v", "libx264", "-crf", "17", src], check=True)
up = json.loads(subprocess.check_output(
    ["curl", "-sf", "-F", f"image=@{src};filename=motion-{a.name}.mp4",
     "-F", "overwrite=true", f"{URL}/upload/image"]))

def n(cls, **inputs):
    return {"class_type": cls, "inputs": inputs}

body = ["6", 0]
wf = {
 "1": n("LoadVideo", file=up["name"]),
 "2": n("GetVideoComponents", video=["1", 0]),
 "3": n("CheckpointLoaderSimple", ckpt_name="sam3.1_multiplex_fp16.safetensors"),
 "4": n("CLIPTextEncode", clip=["3", 1], text="person"),
 "5": n("SAM3_VideoTrack", images=["2", 0], model=["3", 0], conditioning=["4", 0],
        detection_threshold=0.5, max_objects=1, detect_interval=1),
 "6": n("SAM3DBody_Loader", model_file="sam_3d_body_dinov3_bf16.safetensors"),
 "7": n("SAM3DBody_Predict", sam3d_body_model=body, image=["2", 0], track_data=["5", 0],
        run_hand_refinement=a.hands, fov=a.fov, batch_size=16),
 "8": n("SAM3DBody_Smooth", mhr_pose_data=["7", 0], strength=1.0, method="savgol",
        window=7, rotation_threshold_degrees=30.0),
 "9": n("BuildPoseFile", pose_data=["8", 0], sam3d_body_model=body, fps=30.0,
        camera_translation="centered", track_index=0,
        **{"format": "bvh", "format.units": "cm"}),
 "10": n("SaveGLB", mesh=["9", 0], filename_prefix=f"motion/{a.name}-bvh"),
 "11": n("BuildPoseFile", pose_data=["8", 0], sam3d_body_model=body, fps=30.0,
         camera_translation="centered", track_index=0,
         **{"format": "glb", "format.mesh_style": "body_mesh",
            "format.mesh_style.bone_vis": "off", "format.mesh_style.shader": "default",
            "format.bone_smooth_window": 0}),
 "12": n("SaveGLB", mesh=["11", 0], filename_prefix=f"motion/{a.name}-glb"),
 "13": n("SAM3DBody_Render", pose_data=["8", 0], width=0, height=0, background=["2", 0],
         **{"render_style": "mesh", "render_style.shader": "default",
            "render_style.opacity": 0.6, "render_style.person_palette_falloff": 0.6,
            "render_style.region": "full_body"}),
 "14": n("CreateVideo", images=["13", 0], fps=30.0),
 "15": n("SaveVideo", video=["14", 0], filename_prefix=f"motion/{a.name}-overlay",
         **{"format": "auto", "format.codec": "auto"}),
}
req = urllib.request.Request(f"{URL}/prompt", json.dumps({"prompt": wf}).encode(),
                             {"Content-Type": "application/json"})
try:
    pid = json.load(urllib.request.urlopen(req))["prompt_id"]
except urllib.error.HTTPError as e:
    raise SystemExit(e.read().decode()[:4000])
print("queued", pid, flush=True)
t0 = time.time()
while True:
    h = json.load(urllib.request.urlopen(f"{URL}/history/{pid}"))
    if pid in h:
        job = h[pid]; break
    time.sleep(5)
if job["status"]["status_str"] != "success":
    err = next((d for t, d in job["status"]["messages"] if t == "execution_error"), {})
    raise SystemExit(f"{err.get('node_type')}: {err.get('exception_message')}")
print(f"done in {time.time() - t0:.0f}s")

def files(x):
    if isinstance(x, dict):
        if "filename" in x:
            yield x
        else:
            for v in x.values(): yield from files(v)
    elif isinstance(x, list):
        for v in x: yield from files(v)

want = {"10": f"{a.name}.bvh", "12": f"{a.name}.glb", "15": f"{a.name}-overlay.mp4"}
for node, o in job["outputs"].items():
    found = list(files(o))
    if node not in want: continue
    if not found: print("no file in output of node", node, o); continue
    f = found[0]
    q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""),
                                "type": f.get("type", "output")})
    urllib.request.urlretrieve(f"{URL}/view?{q}", out / want[node])
    if want[node].endswith(".glb"):
        fix_lengths(out / want[node])
    print(out / want[node], f"(server: {f['filename']})")
