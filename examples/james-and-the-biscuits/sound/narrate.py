#!/usr/bin/env python3
"""Narration and guest voices from a VoiceStudio-style TTS server you run; every take transcribed back by whisper.

    OMNIVOICE_API_KEY=... narrate.py            # writes ../renders/sound/voice/ and voice/takes.json
"""
import difflib
import io
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "renders/sound/voice"
TTS = os.environ.get("JAMES_TTS_URL", "http://127.0.0.1:3900/generate")
ASR = os.environ.get("JAMES_ASR_URL", "http://127.0.0.1:9000/asr?task=transcribe&language=en&output=json")

VOICES = {  # key: (VoiceStudio design string, speed)
    "librarian": ("female, middle-aged, low pitch, british accent", 0.95),
    "grandpa":   ("male, elderly, low pitch, american accent", 0.95),
    "auntie":    ("female, middle-aged, moderate pitch, american accent", 0.95),
    "uncle":     ("male, middle-aged, low pitch, british accent", 0.95),
}
CAST = {
    "amara": ("female, young adult, moderate pitch, american accent", 1.0),
    "mei":   ("female, young adult, high pitch, american accent", 1.0),
    "dev":   ("male, young adult, moderate pitch, indian accent", 1.0),
    "theo":  ("male, elderly, very low pitch, american accent", 0.95),
}
# Each friend has their own way of saying it; only the first to leave says goodnight.
GUEST_LINES = {
    "amara": {"hello": "Hello, James!",        "goodnight": "Goodnight, James!"},
    "mei":   {"hello": "Hi, James!",           "goodnight": "See you later!"},
    "dev":   {"hello": "Hey there, James!",    "goodnight": "Thanks, James!"},
    "theo":  {"hello": "Good evening, James.",      "goodnight": "Until next time, James."},
}


def captions():
    text = (HERE.parent / "book/captions.md").read_text()
    out = {}
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        slug, _, body = block.partition("\n")
        out[slug.strip()[:2]] = " ".join(body.split()).replace("*", "")
    return out


# Tighter wording for the film at its original shot lengths, where the full page does not fit.
SHORT = {
    "02": "The doors in the flat all had big gaps at the bottom so James could go wherever he liked.",
    "04": "But now and then, friends came up the stairs, ready to make biscuits.",
    "05": "Not cookies. Biscuits. Tall, fluffy, flaky ones. James supervised.",
    "07": "Two and a quarter, with butter. That was the most he was allowed.",
    "08": "Then everyone squeezed in, and ate what they had made. Very good biscuits.",
}
# On the soundtrack the guests call goodnight themselves, so the narrator does not.
AFTER_GOODNIGHT = "There would be a next time. There always was."


def multipart(fields, files=()):
    b = uuid.uuid4().hex
    body = io.BytesIO()
    for k, v in fields.items():
        body.write(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for k, name, data in files:
        body.write(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\nContent-Type: audio/wav\r\n\r\n'.encode())
        body.write(data + b"\r\n")
    body.write(f"--{b}--\r\n".encode())
    return body.getvalue(), {"Content-Type": f"multipart/form-data; boundary={b}"}


def speak(text, instruct, speed, seed):
    data, head = multipart({"text": text, "language": "en", "instruct": instruct, "speed": speed,
                            "seed": seed, "effect_preset": "raw"})
    head["Authorization"] = f"Bearer {os.environ['OMNIVOICE_API_KEY']}"
    for wait in (10, 30, 90, 0):  # the card is shared; a 500 is usually out of memory and passes
        try:
            with urllib.request.urlopen(urllib.request.Request(TTS, data, head), timeout=600) as r:
                return r.read()
        except urllib.error.HTTPError:
            if not wait:
                raise
            time.sleep(wait)


def hear(path):
    data, head = multipart({}, [("audio_file", "x.wav", path.read_bytes())])
    for wait in (5, 20, 60, 0):  # whisper shares a small card with VoiceStudio and recovers by itself
        try:
            with urllib.request.urlopen(urllib.request.Request(ASR, data, head), timeout=600) as r:
                return json.load(r)["text"].strip()
        except urllib.error.HTTPError:
            if not wait:
                raise
            time.sleep(wait)


def score(want, got):
    norm = lambda s: re.sub(r"[^a-z ]", "", s.lower().replace("good night", "goodnight").replace("-", " ").replace("2", "two")).split()
    return round(difflib.SequenceMatcher(None, norm(want), norm(got)).ratio(), 3)


def length(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True)
    return float(r.stdout)


def check(takes, index):
    """Transcribe every take not yet heard; if whisper is out of memory, leave it for next time."""
    for key, t in takes.items():
        if t["heard"] is None:
            try:
                t["heard"] = hear(OUT / f"{key}.wav")
            except urllib.error.HTTPError:
                continue
            t["score"] = score(t["text"], t["heard"])
    index.write_text(json.dumps(takes, indent=1))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    index = OUT / "takes.json"
    takes = json.loads(index.read_text()) if index.exists() else {}
    wanted = [(f"{v}-{slug}", text, *VOICES[v]) for v in VOICES for slug, text in captions().items()]
    wanted += [(f"{v}-{slug}short", text, *VOICES[v]) for v in VOICES for slug, text in SHORT.items()]
    wanted += [(f"{v}-09tail", AFTER_GOODNIGHT, *VOICES[v]) for v in VOICES]
    wanted += [(f"{who}-{key}", text, *CAST[who]) for who in CAST for key, text in GUEST_LINES[who].items()]
    check(takes, index)
    for name, text, instruct, speed in wanted:
        for seed in (7, 8, 9) + ((10, 11, 12, 13, 14) if name.split('-')[0] in CAST else ()):
            key = f"{name}-s{seed}"
            path = OUT / f"{key}.wav"
            if key in takes and path.exists() and takes[key]["text"] == text:
                continue
            path.write_bytes(speak(text, instruct, speed, seed))
            takes[key] = {"text": text, "heard": None, "score": None, "secs": round(length(path), 2)}
            index.write_text(json.dumps(takes, indent=1))
            check(takes, index)
            print(key, takes[key]["score"], takes[key]["secs"], takes[key]["heard"] or "(not heard)", flush=True)


if __name__ == "__main__":
    main()
