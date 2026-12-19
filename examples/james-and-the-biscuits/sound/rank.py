#!/usr/bin/env python3
"""Ranks takes of each effect with CLAP (text-audio similarity). Runs on the render host, on the CPU.

    rank.py prompts.py <folder of name-NN_00001.flac> scores.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import librosa
import soundfile as sf
import torch
from transformers import ClapModel, ClapProcessor

# what a take should NOT be
OTHERS = ["a person talking", "music playing", "an electronic beep", "white noise hiss", "silence"]


def main():
    spec = {}
    exec(Path(sys.argv[1]).read_text(), spec)
    model = ClapModel.from_pretrained("laion/clap-htsat-unfused").eval()
    proc = ClapProcessor.from_pretrained("laion/clap-htsat-unfused")

    def embed_text(texts):
        with torch.no_grad():
            out = model.get_text_features(**proc(text=texts, return_tensors="pt", padding=True))
        e = out if torch.is_tensor(out) else out.pooler_output
        return torch.nn.functional.normalize(e, dim=-1)

    others = embed_text(OTHERS)
    mine = {n: embed_text([p]) for n, (p, _, _) in spec["SFX"].items()}
    scores = {}
    for f in sorted(Path(sys.argv[2]).glob("*.flac")):
        name = f.name.rsplit("-", 1)[0]
        if name not in mine:
            continue
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        x = x.mean(axis=1)
        peak = float(np.abs(x).max())
        level = x / max(peak, 1e-6) * 0.7  # judge the content, not the level
        with torch.no_grad():
            key = "audio" if "audio" in proc.__call__.__code__.co_varnames else "audios"
            out = model.get_audio_features(**proc(**{key: [level]}, sampling_rate=sr, return_tensors="pt"))
        a = torch.nn.functional.normalize(out if torch.is_tensor(out) else out.pooler_output, dim=-1)
        sim = float((a @ mine[name].T)[0, 0])
        rest = (a @ others.T)[0]
        probs = torch.softmax(torch.cat([torch.tensor([sim]), rest]) * 20, 0)
        scores[f.name] = {"name": name, "sim": round(sim, 3), "p": round(float(probs[0]), 3),
                          "worst": OTHERS[int(rest.argmax())], "peak_db": round(20 * np.log10(peak + 1e-9), 1)}
    Path(sys.argv[3]).write_text(json.dumps(scores, indent=1))
    print(len(scores), "scored")
    if len(sys.argv) > 4:
        rank_music(spec["MUSIC"], Path(sys.argv[4]), Path(sys.argv[3]).with_name("music.json"), model, proc, embed_text)


def rank_music(cues, folder, out, model, proc, embed_text):
    """Likeness to the cue's description, less any likeness to a voice, less time spent silent."""
    voices = embed_text(["a person singing", "a person talking"])
    scores = {}
    key = "audio" if "audio" in proc.__call__.__code__.co_varnames else "audios"
    for f in sorted(folder.glob("*.flac")):
        name = f.name.rsplit("-", 2)[0]
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        x = x.mean(axis=1)
        if sr != 48000:
            x, sr = librosa.resample(x, orig_sr=sr, target_sr=48000), 48000
        x = x / max(float(np.abs(x).max()), 1e-6) * 0.7
        blocks = x[: len(x) // (sr // 2) * (sr // 2)].reshape(-1, sr // 2)
        quiet = float((np.sqrt((blocks ** 2).mean(axis=1)) < 0.005).mean())
        sims = []
        for start in range(0, max(len(x) - 5 * sr, 1), 10 * sr):  # CLAP hears 10 s at a time
            with torch.no_grad():
                o = model.get_audio_features(**proc(**{key: [x[start:start + 10 * sr]]}, sampling_rate=sr, return_tensors="pt"))
            a = torch.nn.functional.normalize(o if torch.is_tensor(o) else o.pooler_output, dim=-1)
            sims.append((float((a @ embed_text([cues[name][0]]).T)[0, 0]), float((a @ voices.T).max())))
        like, voiced = np.mean([s[0] for s in sims]), max(s[1] for s in sims)
        scores[f.name] = round(float(like - 0.5 * max(voiced, 0) - quiet), 3)
    out.write_text(json.dumps(scores, indent=1))
    print(len(scores), "music takes scored")


if __name__ == "__main__":
    main()
