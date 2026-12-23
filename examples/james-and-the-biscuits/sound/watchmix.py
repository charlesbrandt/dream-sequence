#!/usr/bin/env python3
"""The comparison version: each shot's sound made by the video-to-audio graph from the picture alone
(first seed of three), laid in the film's order with short crossfades. No narration, no music of ours."""
import subprocess

import numpy as np

import cues
import mix

out = np.zeros((int(sum(cues.ORIGINAL.values()) * mix.RATE), 2), np.float32)
t = 0.0
for shot in cues.ORDER:
    d = cues.ORIGINAL[shot]
    if shot != "00":
        x = mix.load(str(mix.R / f"watch/shot{shot}-0_00001.flac"))
        x = x[: int(d * mix.RATE)]
        x = mix.fade(x, 0.08, 0.12)
        mix.put(out, x, t, 1.0)
    t += d
wav = mix.R / "mixes/watch.wav"
wav.parent.mkdir(parents=True, exist_ok=True)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(mix.RATE), "-ac", "2", "-i", "-",
                "-c:a", "pcm_s24le", wav], input=out.tobytes(), check=True)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mix.FILM, "-i", wav, "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-af", "loudnorm=I=-17:TP=-1.5:LRA=14", "-c:a", "aac", "-b:a", "192k",
                "-t", f"{t:.3f}", mix.R / "mixes/model-audio-only.mp4"], check=True)
wav.unlink()
print("model-audio-only.mp4", t)
