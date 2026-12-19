"""When everything sounds. Times are worked out from the film's own animation code.

Each shot function returns a list of cues with t in seconds from the start of that shot,
so a shot can be made longer without its sounds drifting.
"""
import sys
from math import floor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "blockout/blender"))
import gait  # noqa: E402

# The doors shot now comes after the quiet one, so James walks out to answer the knock.
ORDER = ["00", "01", "03", "02", "04", "05", "06", "07", "08", "09", "10"]
ORIGINAL = {"00": 3.0, "01": 6.0, "02": 6.5, "03": 6.5, "04": 6.5, "05": 7.0,
            "06": 9.5, "07": 7.0, "08": 7.5, "09": 7.0, "10": 8.0}  # shots.py SHOTS + title card


def peaks(hz, phase, until, after=0.05):
    """Times at which sin(2*pi*(hz*t + phase)) is at its top."""
    k = floor(phase - 0.25)
    out = []
    while True:
        t = (0.25 - phase + k) / hz
        k += 1
        if t > until - 0.1:
            return out
        if t >= after:
            out.append(round(t, 3))


def footfalls():
    """(time, paw, size) for every paw the walking cat of shot 02 sets down; size 1 is a full step."""
    out, was = [], {}
    for i in range(int(7.0 * 200)):
        t = i / 200
        p = gait.phase(t)
        for key in gait.OFFSET:
            up = gait.paw(key, p)[2] is not None
            if was.get(key) and not up:
                k = int((p - gait.OFFSET[key]) // 1) - 1
                out.append((round(t, 3), key, gait._size(key, k)))
            was[key] = up
    return out


def hit(t, sound, gain=0.0, pan=0.0, **kw):
    """A one-shot: one sharp event cut out of a take."""
    return dict(kind="hit", t=t, sound=sound, gain=gain, pan=pan, **kw)


def clip(t, sound, gain=0.0, pan=0.0, dur=None, **kw):
    """A stretch of a take, faded in and out."""
    return dict(kind="clip", t=t, sound=sound, gain=gain, pan=pan, dur=dur, **kw)


def bed(sound, gain=0.0, **kw):
    """Under the whole shot, crossfaded with the neighbouring shots."""
    return dict(kind="bed", t=0.0, sound=sound, gain=gain, pan=0.0, **kw)


def voice(t, who, line, gain=0.0, pan=0.0, **kw):
    return dict(kind="voice", t=t, who=who, line=line, gain=gain, pan=pan, **kw)


# Gains are in dB against a common reference per kind, set in mix.py.

def small_laugh(t, gain, short=False):
    """Friends laughing in a living room: a soft group laugh with a couple of single chuckles on top, not a crowd."""
    out = [clip(t, "laugh_soft", gain, dur=2.0 if short else 2.6, lowpass=6000),
           clip(t + 0.35, "chuckle", gain - 3, dur=1.4, pan=-0.45, take=0),
           clip(t + 0.9, "chuckle", gain - 4, dur=1.3, pan=0.5, take=1, pitch=0.92)]
    return out if not short else out[:2]


def s00(d):
    return [bed("room_day", -6)]


def s01(d):
    return [bed("room_day", 0),
            clip(0.5, "snore", -13, dur=d - 1.0)]


def s02(d):
    out = [bed("room_day", -2)]
    # He is a small cat: light pats, softer for the small shuffling steps, and nothing once he is almost still
    for t, key, size in footfalls():
        if size >= 0.5 and t < 4.7:
            out.append(hit(t, "paw_soft", -14 + 6 * (size - 1) - (3 if key[0] == "B" else 0),
                           pan=0.12 if key[1] == "L" else -0.12, maxlen=0.12, lowpass=2800))
    out.append(clip(5.95, "mrrp", -5, dur=1.0))  # he arrives and looks up
    return out


def s03(d):
    return [bed("city_window", -4, lowpass=2200), bed("room_day", -8),
            clip(2.0, "taxi_pass", -8, dur=4.0, lowpass=2600, pan=0.0),
            clip(0.4, "pigeon", -9, dur=1.8, lowpass=3500, pan=0.3),
            clip(4.6, "pigeon", -11, dur=1.7, lowpass=3500, pan=0.3),
            clip(1.5, "purr", -15, dur=d - 2.0)]


def s04(d):
    out = [bed("room_day", -5),
           clip(0.05, "knock", -3, dur=1.0),
           clip(0.75, "door_open", -10, dur=0.9)]
    order = ("mei", "theo", "amara", "dev")
    pan = {"amara": -0.3, "mei": -0.25, "dev": 0.3, "theo": 0.3}
    for n, who in enumerate(order):
        go = 1.1 + 0.42 * n  # shots.py: each shoots up the stairs, stops dead and wobbles
        out.append(hit(go, "whoosh", -12, pan[who], maxlen=0.5))
        out.append(hit(go + 0.38, "boing", -9, pan[who], maxlen=0.6, pitch=1.0 + 0.09 * n))
    out.append(clip(1.35, "mrrp", -6, dur=0.8))  # James looks up with a start
    out.append(clip(2.6, "bags", -13, dur=2.0))
    out.append(clip(2.9, "hello_walla", -17, dur=2.4, lowpass=5000))
    for who, t, g in (("amara", 3.1, -3), ("mei", 3.38, -5), ("dev", 3.55, -4), ("theo", 3.95, -6)):
        out.append(voice(t, who, "hello", g, pan[who]))
    return out


def s05(d):
    out = [bed("kitchen_bed", -5),
           clip(0.2, "butter_cut", -10, pan=-0.3, dur=d - 0.4),
           clip(0.5, "pan_grease", -15, pan=-0.6, dur=d - 1.0)]
    out += [hit(t, "knife_chop", -7, pan=0.05, maxlen=0.45) for t in peaks(0.7, 0.3, d)]
    out += [hit(t, "dough_thump", -5, pan=0.45, maxlen=0.45) for t in peaks(0.8, 0.0, d)]
    out += small_laugh(3.0, -12)
    return out


def s06(d):
    out = [bed("room_day", -6),
           clip(0.0, "purr", -10, dur=5.8),
           clip(5.8, "purr", -2, dur=d - 5.8, pan=0.0)]  # cut to the paws: he fills the ears too
    # the right paw presses at 0.25 s, the left at 0.75 s, and so on; Dev's dough keeps the beat
    for i, t in enumerate(peaks(1.0, 0.0, d, 0.0) + peaks(1.0, 0.5, d, 0.0)):
        right = (t - 0.25) % 1.0 < 0.1
        close = t >= 5.8
        out.append(hit(t, "cushion_pad", -5 if close else -10, pan=0.15 if right else -0.15, maxlen=0.35))
        if not close:
            out.append(hit(t, "dough_thump", -17, pan=0.1, maxlen=0.35, lowpass=1800))
    out.append(clip(2.1, "giggle", -10, pan=-0.45, dur=1.9))
    out.append(clip(6.2, "giggle", -19, pan=-0.45, dur=1.6, lowpass=3000))
    return out


def s07(d):
    return [bed("room_day", -6),
            hit(1.93, "plate_down", -3, maxlen=1.2),
            clip(2.1, "butter_sizzle", -16, dur=4.0),
            clip(4.05, "mrrp", -8, dur=0.9),  # eyes slide to the basket
            clip(4.6, "purr", -12, dur=d - 4.8)]


def s08(d):
    out = [bed("eating_walla", -3), bed("room_night", -9),
           clip(0.5, "purr", -17, dur=d - 1.0)]
    out += small_laugh(1.0, -8) + small_laugh(5.2, -12, short=True)
    out += [hit(t, "cutlery", g, pan=p, maxlen=0.7) for t, p, g in ((0.6, 0.4, -13), (3.7, -0.4, -12), (6.1, 0.25, -14))
            if t < d - 0.3]
    out += [hit(t, "crunch", -14, pan=p, maxlen=0.6) for t, p in ((2.3, -0.3), (4.6, 0.35))]
    return out


def s09(d):
    out = [bed("room_night", -4)]
    # they wave in turn from 0.3 s and their mouths move until 4 s
    for t, who, pan, g in ((0.35, "amara", -0.5, -2), (0.95, "mei", -0.3, -4), (1.55, "dev", 0.3, -3), (2.1, "theo", 0.5, -5)):
        out.append(voice(t, who, "goodnight", g, pan, reverb=0.3))
    out.append(clip(3.9, "stairs", -9, dur=d - 3.9, reverb=0.2))
    out.append(clip(5.45, "mrrp", -11, dur=0.9, reverb=0.25))
    out.append(hit(d - 0.75, "door_far", -8, maxlen=0.75, reverb=0.3))
    return out


def s10(d):
    return [bed("room_night", 0),
            clip(1.2, "siren_far", -15, dur=min(5.5, d - 1.5), pan=0.3, lowpass=3000),
            clip(0.4, "snore", -9, dur=d - 0.8),
            clip(0.4, "purr", -17, dur=d - 0.8)]


SHOTS = {"00": s00, "01": s01, "02": s02, "03": s03, "04": s04, "05": s05,
         "06": s06, "07": s07, "08": s08, "09": s09, "10": s10}

# (first shot, offset s, cue, dB). Near quiet while James is alone, a band once friends are over.
SCORE = [
    ("00", 0.0, "alone", -2),
    ("01", 1.0, "alone", -9),
    ("04", 1.0, "guests", 0),
    ("05", 0.0, "kitchen", -2),
    ("06", 0.0, "guests", -5),
    ("06", 5.8, None, 0),       # nothing but James
    ("07", 0.0, "supper", -5),
    ("08", 0.0, "supper", -2),
    ("09", 3.0, "lullaby", -3),
]
