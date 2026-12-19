#!/usr/bin/env python3
"""Lays the generated sounds on the film.

    mix.py                  every version in VERSIONS whose parts exist
    mix.py narrated ...     only those

Reads ../renders/sound/{sfx,music,voice,maya1} and writes ../renders/sound/mixes/<name>.mp4
with a .cues.json beside it saying which take landed where.
"""
import json
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

import cues

HERE = Path(__file__).resolve().parent
R = HERE.parent / "renders/sound"
FILM = HERE.parent / "renders/blockout/james-blockout-v8.mp4"
FALLBACK = {"paw_soft": "paw_steps", "laugh_soft": "giggle", "chuckle": "giggle"}  # until the new takes are ranked
RATE = 48000

# name: film, shot lengths, narrator, script, music model, effects
VERSIONS = {
    "effects-only":      dict(narrator=None, script="short", music=None),
    "music-and-effects": dict(narrator=None, script="short", music="ace"),
    "narrated":          dict(narrator="librarian", script="short", music="ace"),
    "narrated-mm3":      dict(narrator="librarian", script="short", music="mm3"),
    "narrated-grandpa":  dict(narrator="grandpa", script="short", music="ace"),
    "narrated-maya":     dict(narrator="bedtime", script="short", music="ace"),
    "readaloud":         dict(narrator="librarian", script="full", music="ace", long=True),
    "readaloud-maya":    dict(narrator="bedtime", script="full", music="mm3", long=True),
    # the readaloud-maya film and timing, with no speech at all: effects and music only
    "readaloud-maya-music-and-effects": dict(narrator="bedtime", script="full", music="mm3", long=True, mute=True,
                                             film="readaloud-maya"),
    # original shot lengths, no narrator, music from mm3; of the guests only the listed ones speak
    "condensed-music-and-effects": dict(narrator=None, script="short", music="mm3", voices={"amara"}),
    "readaloud-neighbour": dict(narrator="neighbour", script="full", music="ace", long=True),
}


def db(x):
    return 10 ** (x / 20)


def read(path, extra=()):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, *extra, "-ac", "2", "-ar", str(RATE),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


load = lru_cache(maxsize=None)(lambda path: read(path))


def envelope(x, ms=5):
    n = int(RATE * ms / 1000)
    m = np.abs(x).max(axis=1)
    m = m[: len(m) // n * n].reshape(-1, n)
    return np.sqrt((m ** 2).mean(axis=1) + 1e-12), n


def active_rms(x):
    """RMS of the parts that are not near-silent."""
    e, _ = envelope(x, 20)
    loud = e[e > e.max() * db(-25)]
    return float(np.sqrt((loud ** 2).mean())) if len(loud) else 1e-6


def fade(x, a=0.01, b=0.05):
    x = x.copy()
    na, nb = min(int(a * RATE), len(x) // 2), min(int(b * RATE), len(x) // 2)
    if na:
        x[:na] *= np.linspace(0, 1, na)[:, None]
    if nb:
        x[-nb:] *= np.linspace(1, 0, nb)[:, None]
    return x


def trim(x, floor=-38, pad=0.04):
    e, n = envelope(x, 10)
    on = np.where(e > e.max() * db(floor))[0]
    if not len(on):
        return x
    return fade(x[max(on[0] * n - int(pad * RATE), 0): (on[-1] + 1) * n + int(2 * pad * RATE)], 0.005, 0.03)


# ------------------------------------------------------------ takes
@lru_cache(maxsize=None)
def ranked(name):
    """Takes of one effect, best first, by the CLAP ranking made on the render host."""
    scores = json.loads((R / "scores.json").read_text())
    if not any(s["name"] == name for s in scores.values()):
        name = FALLBACK.get(name, name)
    rows = [(f, s) for f, s in scores.items() if s["name"] == name and s["peak_db"] > -50]
    if not rows:
        rows = [(f, s) for f, s in scores.items() if s["name"] == name]
    rows.sort(key=lambda r: -(r[1]["p"] + r[1]["sim"]))
    return [R / "sfx" / f for f, _ in rows]


@lru_cache(maxsize=None)
def strikes(name, maxlen):
    """Single sharp events cut out of the best takes, loudest-first within each take."""
    found = []
    for path in ranked(name)[:4]:
        x = load(path)
        e, n = envelope(x)
        top = e.max()
        i, mine = 0, []
        while i < len(e):
            before = e[max(i - 12, 0):i].mean() if i else 0.0
            if e[i] > top * db(-16) and e[i] > 2.5 * before:
                start = max(i * n - int(0.008 * RATE), 0)
                seg = x[start:start + int(maxlen * RATE)]
                se, sn = envelope(seg)
                k = int(se.argmax())
                quiet = np.where(se[k:] < se[k] * db(-30))[0]
                if len(quiet):
                    seg = seg[: max((k + quiet[0] + 4) * sn, int(0.05 * RATE))]
                mine.append((float(np.abs(seg).max()), fade(seg, 0.003, min(0.08, len(seg) / RATE / 3)), path.name))
                i += max(len(seg) // n, 1)
            else:
                i += 1
        mine.sort(key=lambda m: -m[0])
        found += mine[:4]
    if not found:
        raise SystemExit(f"no strike found for {name}")
    return tuple(found)


def lowpass(x, hz):
    f = np.fft.rfft(x, axis=0)
    freq = np.fft.rfftfreq(len(x), 1 / RATE)
    f *= (1 / np.sqrt(1 + (freq / hz) ** 6))[:, None]
    return np.fft.irfft(f, len(x), axis=0).astype(np.float32)


def reverb(x, wet, secs=0.9):
    rng = np.random.default_rng(3)
    n = int(secs * RATE)
    ir = rng.standard_normal((n, 2)) * np.exp(-6.9 * np.arange(n) / n)[:, None]
    ir[: int(0.012 * RATE)] = 0
    ir /= np.sqrt((ir ** 2).sum(axis=0))
    size = 1 << int(np.ceil(np.log2(len(x) + n)))
    tail = np.fft.irfft(np.fft.rfft(x, size, axis=0) * np.fft.rfft(ir, size, axis=0), size, axis=0)[: len(x) + n]
    out = np.zeros((len(x) + n, 2), np.float32)
    out[: len(x)] += x
    out += wet * tail.astype(np.float32)
    return out


def pitched(x, rate):
    t = np.arange(0, len(x) - 1, rate)
    return np.stack([np.interp(t, np.arange(len(x)), x[:, c]) for c in (0, 1)], axis=1).astype(np.float32)


def looped(x, n, cross=1.0):
    """Repeats a steady sound to n samples, crossfading the joins."""
    k = min(int(cross * RATE), len(x) // 3)
    out = x.copy()
    ramp = np.linspace(0, 1, k)[:, None]
    while len(out) < n:
        out[-k:] = out[-k:] * np.sqrt(1 - ramp) + x[:k] * np.sqrt(ramp)
        out = np.concatenate([out, x[k:]])
    return out[:n]


def busiest(x, n):
    """The n samples of x with the most going on."""
    if len(x) <= n:
        return x
    e, step = envelope(x, 50)
    w = max(n // step, 1)
    total = np.convolve(e ** 2, np.ones(w), "valid")
    # start a touch before the first loud moment inside the best window
    best = int(total.argmax())
    lead = np.where(e[: best + w] > e[best: best + w].max() * db(-18))[0]
    first = int(lead[lead >= max(best - w // 2, 0)][0]) if len(lead) else best
    start = min(max(first * step - int(0.1 * RATE), 0), len(x) - n)
    return x[start:start + n]


# ------------------------------------------------------------ voices
@lru_cache(maxsize=None)
def voice_take(who, line):
    """(path, seconds) of the take to use: transcribed right, and of ordinary length."""
    maya = json.loads((R / "maya1/takes.json").read_text()) if (R / "maya1/takes.json").exists() else {}
    if who in ("bedtime", "neighbour") or any(re.fullmatch(rf"{who}-{line}-s\d+", k) for k in maya):
        checks = maya  # the friends' lines come from Maya1 now: VoiceStudio had no room to load
        folder = R / "maya1"
    else:
        checks = json.loads((R / "voice/takes.json").read_text())
        folder = R / "voice"
    rows = [(k, v) for k, v in checks.items() if re.fullmatch(rf"{who}-{line}-s\d+", k)]
    if not rows:
        raise KeyError(f"no take of {who}-{line}")
    best = max(v["score"] for _, v in rows)
    good = sorted((r for r in rows if r[1]["score"] >= best - 0.01), key=lambda r: r[1]["secs"])
    # a narrator takes the middle length; a friend's one-liner the shortest clean take, so they never run on
    key, v = good[len(good) // 2] if who in ("bedtime", "neighbour", "librarian", "grandpa", "auntie", "uncle") else good[0]
    if best < 0.6:  # a guest line too short for whisper to agree on is still better than noise
        print(f"  warning: {who}-{line} best transcript score {best}: {v['heard']!r}")
    return folder / f"{key}.wav"


def narration_line(shot, script):
    if script == "short":
        if shot == "09":
            return "09tail"
        return f"{shot}short" if shot in ("02", "04", "05", "07", "08") else shot
    return "09tail" if shot == "09" else shot


# Maya1's own file names use the plain shot number for the goodnight tail.
def narrator_take(who, line):
    if who in ("bedtime", "neighbour") and line == "09tail":
        line = "09"
    return trim(load(voice_take(who, line)))


LEAD = {"00": 0.5, "09": 4.6}


def lengths(version):
    """Shot lengths for a version: the film's own, or stretched until the narration fits."""
    out = {shot: cues.ORIGINAL[shot] for shot in cues.ORDER}
    if version.get("long"):
        for shot in out:
            if shot == "00":
                continue
            secs = len(narrator_take(version["narrator"], narration_line(shot, "full"))) / RATE
            need = LEAD.get(shot, 0.6) + secs + 0.8
            out[shot] = max(out[shot], round(need * 2) / 2)
    return out


# ------------------------------------------------------------ the mix
def put(bus, x, t, gain, pan=0.0):
    i = int(t * RATE)
    if i >= len(bus) or i + len(x) <= 0:
        return
    if i < 0:
        x, i = x[-i:], 0
    x = x[: len(bus) - i]
    a = (pan + 1) * np.pi / 4
    bus[i:i + len(x)] += x * gain * np.array([np.cos(a), np.sin(a)], np.float32) * np.sqrt(2)


def effect(c, shot_len, turn):
    """The audio and linear gain for one cue."""
    if c["kind"] == "hit":
        pool = strikes(c["sound"], c.get("maxlen", 0.5))
        _, x, source = pool[turn[c["sound"]] % len(pool)]
        turn[c["sound"]] += 1
        gain = db(-8 + c["gain"]) / max(float(np.abs(x).max()), 1e-6)
    else:
        path = ranked(c["sound"])[c.get("take", 0)]
        x, source = load(path), path.name
        if c["kind"] == "bed":
            x = looped(x, int((shot_len + 0.8) * RATE))
            x = fade(x, 0.8, 0.8)
            gain = db(-38 + c["gain"]) / active_rms(x)
        else:
            x = trim(x, -42)
            if c.get("dur"):
                n = int(c["dur"] * RATE)
                x = looped(x, n) if len(x) < n and c["sound"] in ("purr", "snore", "butter_cut", "pan_grease") else busiest(x, n)
            x = fade(x, min(0.15, len(x) / RATE / 4), min(0.3, len(x) / RATE / 3))
            gain = db(-25 + c["gain"]) / active_rms(x)
        gain = min(gain, db(-4) / max(float(np.abs(x).max()), 1e-6))  # never blow up a sparse take
    if c.get("pitch"):
        x = pitched(x, c["pitch"])
    if c.get("lowpass"):
        x = lowpass(x, c["lowpass"])
    if c.get("reverb"):
        x = reverb(x, c["reverb"])
    return x, gain, source


@lru_cache(maxsize=None)
def cue_music(name, model):
    """The take of one music cue: scored on the render host if possible, else the first."""
    scores = json.loads((R / "music.json").read_text()) if (R / "music.json").exists() else {}
    takes = sorted((R / "music").glob(f"{name}-{model}-*.flac"))
    if not takes:
        raise KeyError(f"no music take {name}-{model}")
    return max(takes, key=lambda p: scores.get(p.name, 0))


def reordered_film():
    """v8 with the quiet shot before the doors, cut from the film itself at the shot boundaries."""
    out = R / "video/v8-doors-after-quiet.mp4"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    starts, t = {}, 0.0
    for shot, d in cues.ORIGINAL.items():
        starts[shot] = (t, d)
        t += d
    parts = [f"[0:v]trim={starts[s][0]}:{starts[s][0] + starts[s][1]},setpts=PTS-STARTPTS[v{i}]" for i, s in enumerate(cues.ORDER)]
    chain = "".join(f"[v{i}]" for i in range(len(cues.ORDER)))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(FILM), "-filter_complex",
                    ";".join(parts) + f";{chain}concat=n={len(cues.ORDER)}:v=1[v]", "-map", "[v]",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def mix(name, version, film=None, tag=""):
    secs = lengths(version)
    starts, t = {}, 0.0
    for shot, d in secs.items():
        starts[shot] = t
        t += d
    total = t
    size = int(total * RATE)
    fx, speech, music = (np.zeros((size, 2), np.float32) for _ in range(3))
    log, turn = [], __import__("collections").defaultdict(int)

    narr = version["narrator"]
    mute = version.get("mute")  # the narrator only sets the shot lengths; nothing is spoken
    spoken = {}  # shot: (start, end) of the narrator's line, absolute seconds
    if narr and not mute:
        for shot, d in secs.items():
            if shot == "00":
                continue
            line = narration_line(shot, version["script"])
            x = narrator_take(narr, line)
            at = starts[shot] + min(LEAD.get(shot, 0.6), max(d - len(x) / RATE - 0.15, 0.1))
            put(speech, x, at, db(-19) / active_rms(x))
            spoken[shot] = (at, at + len(x) / RATE)
            log.append({"t": round(at, 2), "secs": round(len(x) / RATE, 2), "narration": f"{narr}-{line}"})
            if len(x) / RATE > d - 0.1:
                print(f"  warning: {name} shot {shot}: narration {len(x) / RATE:.1f}s in a {d}s shot")

    for shot, d in secs.items():
        pushed = 0.0
        for c in cues.SHOTS[shot](d):
            if c["kind"] == "voice" and (mute or c["who"] not in version.get("voices", {c["who"]})):
                continue
            if c["kind"] == "voice":
                x = trim(load(voice_take(c["who"], c["line"])))
                # a friend never talks over the narrator: wait for the line to end, keeping the order
                if shot in spoken and spoken[shot][0] - 0.2 <= starts[shot] + c["t"] <= spoken[shot][1]:
                    c = dict(c, t=max(spoken[shot][1] + 0.15 - starts[shot], pushed + 0.4))
                    pushed = c["t"]
                if c.get("reverb"):
                    x = reverb(x, c["reverb"])
                put(speech, x, starts[shot] + c["t"], db(-23 + c["gain"]) / active_rms(x), c["pan"])
                log.append({"t": round(starts[shot] + c["t"], 2), "voice": f"{c['who']}-{c['line']}"})
                continue
            x, gain, source = effect(c, d, turn)
            at = starts[shot] + c["t"] - (0.4 if c["kind"] == "bed" else 0.0)
            put(fx, x, at, gain, c["pan"])
            log.append({"t": round(at, 2), c["kind"]: c["sound"], "take": source})

    if version["music"]:
        marks = [(starts[s] + off, cue, gain) for s, off, cue, gain in cues.SCORE]
        for i, (at, cue, gain) in enumerate(marks):
            if cue is None:
                continue
            end = marks[i + 1][0] if i + 1 < len(marks) else total
            x = load(cue_music(cue, version["music"]))
            x = trim(x, -35)
            n = int((end - at + 0.8) * RATE)
            x = looped(x, n, 2.0) if len(x) < n else x[:n]
            x = fade(x, 0.6, 1.5 if i + 1 < len(marks) else 3.0)
            # with no voice to lead, the music can come forward
            level = (-30 if narr and not mute else -27) + gain
            put(music, x, at, db(level) / active_rms(x))
            log.append({"t": round(at, 2), "music": cue, "take": cue_music(cue, version["music"]).name})
        # duck under speech
        n = int(0.05 * RATE)
        e = np.abs(speech).max(axis=1)
        blocks = e[: size // n * n].reshape(-1, n).max(axis=1)
        on = (blocks > db(-45)).astype(np.float32)
        on = np.convolve(np.maximum.reduce([np.roll(on, k) for k in (-4, 0, 6)]), np.ones(9) / 9, "same")
        curve = np.interp(np.arange(size), np.arange(len(on)) * n + n / 2, on).astype(np.float32)
        music *= (1 - (1 - db(-7)) * curve)[:, None]
        fx *= (1 - (1 - db(-3)) * curve)[:, None]

    master = np.tanh((fx + speech + music) * 1.0).astype(np.float32)
    out = R / "mixes"
    out.mkdir(parents=True, exist_ok=True)
    wav = out / f"{name}.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-",
                    "-c:a", "pcm_s24le", wav], input=master.tobytes(), check=True)

    video = R / f"video/{version.get('film', name)}.mp4" if version.get("long") else (film or reordered_film())
    name += tag
    target = "loudnorm=I=-17:TP=-1.5:LRA=14"
    first = subprocess.run(["ffmpeg", "-hide_banner", "-i", wav, "-af", target + ":print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, check=True).stderr
    m = json.loads(first[first.rindex("{"): first.rindex("}") + 1])
    second = (f"{target}:linear=true:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
              f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", wav, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-af", second, "-ar", str(RATE), "-c:a", "aac", "-b:a", "192k",
                    "-t", f"{total:.3f}", out / f"{name}.mp4"], check=True)
    wav.unlink()
    (out / f"{name}.cues.json").write_text(json.dumps(sorted(log, key=lambda r: r["t"]), indent=1))
    print(f"{name}: {total:.1f}s, input loudness {m['input_i']} LUFS -> {out / f'{name}.mp4'}")


def main():
    """mix.py [--film path/to/film.mp4] [names...]: --film puts the sound on a newer render of the film (already in
    the current shot order, same shot lengths) and adds its file stem's last word (v10) to the output names."""
    args = sys.argv[1:]
    film, tag = None, ""
    if "--film" in args:
        i = args.index("--film")
        film = Path(args[i + 1]).resolve()
        tag = "-" + film.stem.split("-")[-1]
        del args[i:i + 2]
    for name in args or VERSIONS:
        version = VERSIONS[name]
        if film and version.get("long"):
            continue  # the stretched films are rendered by readaloud.py, not taken from a given film
        if version.get("long") and not (R / f"video/{version.get('film', name)}.mp4").exists():
            print(f"{name}: skipped, render its film first (readaloud.py)")
            continue
        try:
            mix(name, version, film, tag)
        except (KeyError, FileNotFoundError) as e:
            print(f"{name}: skipped, missing {e}")


if __name__ == "__main__":
    main()
