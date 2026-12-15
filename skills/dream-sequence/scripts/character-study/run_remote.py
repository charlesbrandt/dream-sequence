#!/usr/bin/env python3
"""Render one round-NN.py on the render host itself (stdlib only), e.g. from a job queue. Finished images are skipped."""
import json, runpy, sys, time, urllib.parse, urllib.request
from pathlib import Path

C = "http://localhost:8188"
here = Path(__file__).resolve().parent
name = sys.argv[1]
r = runpy.run_path(str(here / f"{name}.py"))
out = here / name
out.mkdir(exist_ok=True)


def http(path, data=None, headers={"Content-Type": "application/json"}):
    if isinstance(data, dict):
        data = json.dumps(data).encode()
    with urllib.request.urlopen(urllib.request.Request(C + path, data=data, headers=headers), timeout=120) as f:
        return json.loads(f.read())


def node(cls, **inputs):
    return {"class_type": cls, "inputs": inputs}


def krea(p, seed, prefix):
    return {
        "1": node("UNETLoader", unet_name="krea2_turbo_fp8_scaled.safetensors", weight_dtype="default"),
        "2": node("CLIPLoader", clip_name="qwen3vl_4b_fp8_scaled.safetensors", type="krea2", device="default"),
        "3": node("VAELoader", vae_name="qwen_image_vae.safetensors"),
        "4": node("CLIPTextEncode", clip=["2", 0], text=p),
        "4n": node("ConditioningZeroOut", conditioning=["4", 0]),
        "5": node("EmptyLatentImage", width=896, height=1200, batch_size=1),
        "6": node("KSampler", model=["1", 0], positive=["4", 0], negative=["4n", 0], latent_image=["5", 0], seed=seed,
                  steps=8, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0),
        "7": node("VAEDecode", samples=["6", 0], vae=["3", 0]),
        "8": node("SaveImage", images=["7", 0], filename_prefix=prefix),
    }


def edit(p, seed, prefix):
    up = f"{here.name}-{name}-source.png"
    body = (f'--XbX\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
            f'--XbX\r\nContent-Disposition: form-data; name="image"; filename="{up}"\r\nContent-Type: image/png\r\n\r\n').encode()
    body += (here / r["SOURCE"]).read_bytes() + b"\r\n--XbX--\r\n"
    http("/upload/image", body, {"Content-Type": "multipart/form-data; boundary=XbX"})
    return {
        "img1": node("LoadImage", image=up),
        "1": node("UNETLoader", unet_name="qwen_image_2.1_bf16.safetensors", weight_dtype="default"),
        "1c": node("QwenImage21Cache", model=["1", 0], device="auto", dtype="default"),
        "2": node("CLIPLoader", clip_name="qwen3vl_8b_bf16.safetensors", type="qwen_image", device="default"),
        "3": node("VAELoader", vae_name="qwen_image_2.1_vae_bf16.safetensors"),
        "4": node("TextEncodeQwenImage21", clip=["2", 0], vae=["3", 0], prompt=p, negative_prompt="", resolution=1024,
                  **{"images.image_1": ["img1", 0]}),
        "6": node("KSampler", model=["1c", 0], positive=["4", 0], negative=["4", 1], latent_image=["4", 2], seed=seed,
                  steps=25, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0),
        "7": node("VAEDecode", samples=["6", 0], vae=["3", 0]),
        "8": node("SaveImage", images=["7", 0], filename_prefix=prefix),
    }


failed = 0
for i, (take, prompt) in enumerate(r["TAKES"], 1):
    dest = out / f"{i:02d}-{take}.png"
    if dest.exists():
        continue
    wf = {"krea": krea, "edit": edit}[r["KIND"]](prompt, r["SEED"], f"sketches/{here.name}/{name}/{dest.stem}")
    pid = http("/prompt", {"prompt": wf})["prompt_id"]
    while pid not in (h := http(f"/history/{pid}")):
        time.sleep(3)
    imgs = [im for o in h[pid]["outputs"].values() for im in o.get("images", [])]
    if not imgs:
        print("FAILED", dest.stem, json.dumps(h[pid]["status"])[:900], flush=True)
        failed += 1
        continue
    q = urllib.parse.urlencode({k: imgs[0][k] for k in ("filename", "subfolder", "type")})
    tmp = dest.with_suffix(".part")
    urllib.request.urlretrieve(f"{C}/view?{q}", tmp)
    tmp.rename(dest)
    print("ok", dest.name, flush=True)
sys.exit(1 if failed else 0)
