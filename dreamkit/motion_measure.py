"""Measure what a BVH clip does: gait, direction, and whether it starts or stops.

Only the hips and legs are read, so this works on any biped skeleton whose thigh
and foot joints can be named (see dreamkit/joints.py). Speeds are in leg lengths per second,
which makes units and body size drop out.

It answers for locomotion and abstains otherwise: a dancer crosses the floor at
walking speed too.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from dreamkit import joints as joint_names

# Label printed for a clip -> the skeletons in dreamkit/joints.py it may be (first match wins).
# The labels are what motion_classify.py prints; the file's own leg names come from joints.py.
SKELETONS = {
    "cmu/accad": ("cmu", "accad", "accad-short"),
    "100style": ("100style",),
    "our capture": ("mhr",),
}

# Speeds are in leg lengths per second. Checked with motion_classify.py --score.
IDLE_BELOW = 0.20
# Walk or run is decided by foot contact, not speed (100STYLE jogs slower than CMU
# walks): the share of time neither foot is planted. Between the two, no answer.
PLANTED_BELOW = 0.45   # a foot is planted when it moves slower than this share of the hips
WALK_BELOW = 0.15
RUN_ABOVE = 0.22
# What it takes to call something locomotion at all. A freestyle dance fails the first two.
TRAVEL_SPEED = 0.35
TRAVEL_SECONDS = 1.0
STEADY = 0.80        # share of moving time going one way relative to the body; dances sit well below


@dataclass
class Joint:
    name: str
    parent: int
    offset: np.ndarray
    channels: list
    first: int  # column of its first channel


def read_bvh(path):
    head, _, motion = Path(path).read_text(errors="replace").partition("MOTION")
    joints, stack, column, pending = [], [], 0, None
    tokens = iter(head.split())
    for token in tokens:
        if token in ("ROOT", "JOINT"):
            pending = next(tokens)
        elif token == "End":
            next(tokens)
            pending = ""
        elif token == "{":
            joints.append(Joint(pending, stack[-1] if stack else -1, np.zeros(3), [], column))
            stack.append(len(joints) - 1)
        elif token == "}":
            stack.pop()
        elif token == "OFFSET":
            joints[stack[-1]].offset = np.array([float(next(tokens)) for _ in range(3)])
        elif token == "CHANNELS":
            joint = joints[stack[-1]]
            joint.channels = [next(tokens) for _ in range(int(next(tokens)))]
            joint.first, column = column, column + len(joint.channels)
    timing = re.search(r"Frame Time:\s*([\d.eE+-]+)[^\n]*\n", motion)
    if not timing or not joints:
        raise ValueError(f"not a BVH: {path}")
    rows = [line.split() for line in motion[timing.end():].splitlines() if line.strip()]
    data = np.array([r for r in rows if len(r) == column], float)
    return joints, data, float(timing[1])


def positions(joints, data, names):
    """World position per frame, (frames, 3), of each named joint."""
    index = {j.name: i for i, j in enumerate(joints) if j.name}
    need = set()
    for name in names:
        i = index[name]
        while i >= 0:
            need.add(i)
            i = joints[i].parent
    n = len(data)
    rot, pos = {}, {}
    for i in sorted(need):  # parents precede children in a BVH
        j = joints[i]
        local_t = np.tile(j.offset, (n, 1))
        local_r = np.tile(np.eye(3), (n, 1, 1))
        for k, channel in enumerate(j.channels):
            values = data[:, j.first + k]
            axis = "XYZ".index(channel[0].upper())
            if channel.lower().endswith("position"):
                local_t[:, axis] = values  # replaces the offset, as Blender writes it
            else:
                c, s = np.cos(np.radians(values)), np.sin(np.radians(values))
                a, b = (axis + 1) % 3, (axis + 2) % 3
                m = np.tile(np.eye(3), (n, 1, 1))
                m[:, a, a], m[:, a, b], m[:, b, a], m[:, b, b] = c, -s, s, c
                local_r = local_r @ m
        if j.parent < 0:
            pos[i], rot[i] = local_t, local_r
        else:
            p = j.parent
            pos[i] = pos[p] + np.einsum("nij,nj->ni", rot[p], local_t)
            rot[i] = rot[p] @ local_r
    return [pos[index[name]] for name in names]


@dataclass
class Measured:
    seconds: float
    speed: float        # median, leg lengths per second
    action: str         # idle, walk, run, or "" when unsure
    why: str            # what decided the action, or why there is none
    direction: str      # forward, backward, sideways, or ""
    phase: str          # start, stop, or ""
    steady: float       # share of moving time spent in the dominant direction
    skeleton: str


def measure(path, frames=None):
    joints, data, dt = read_bvh(path)
    if frames:
        data = data[frames[0]:frames[1]]
    elif len(data) > 2:
        data = data[1:]  # several converters put a T-pose in frame 0
    have = {j.name for j in joints}
    skeleton, leg = None, None
    for label, keys in SKELETONS.items():
        for key in keys:
            names = [joint_names.native(key, std) for std in joint_names.LEG_NAMES]
            if set(names) <= have:
                skeleton, leg = label, names
                break
        if skeleton:
            break
    if not skeleton:
        raise ValueError("unknown skeleton: add its leg joints to dreamkit/joints.py")
    if len(data) < 5:
        raise ValueError("fewer than 5 frames")
    lt, lk, lf, rt, rk, rf = positions(joints, data, leg)
    leg = np.median(np.linalg.norm(lt - lk, axis=1) + np.linalg.norm(lk - lf, axis=1))
    hips = (lt + rt) / 2

    drop = np.median(hips - (lf + rf) / 2, axis=0)
    up = np.zeros(3)
    axis = int(np.abs(drop).argmax())
    up[axis] = np.sign(drop[axis])
    left = lt - rt
    left -= np.outer(left @ up, up)
    left /= np.linalg.norm(left, axis=1, keepdims=True) + 1e-9
    forward = np.cross(left, up)

    w = max(1, min(int(round(0.25 / dt)), len(data) // 3))
    velocity = (hips[w:] - hips[:-w]) / (w * dt) / leg
    velocity -= np.outer(velocity @ up, up)
    mid = slice(w // 2, w // 2 + len(velocity))
    along = (velocity * forward[mid]).sum(1)
    across = (velocity * left[mid]).sum(1)
    speed = np.linalg.norm(velocity, axis=1)

    moving = speed > IDLE_BELOW
    direction, steady = "", 0.0
    if moving.any():
        kind = np.where(np.abs(across) > np.abs(along), "sideways",
                        np.where(along > 0, "forward", "backward"))[moving]
        values, counts = np.unique(kind, return_counts=True)
        direction, steady = str(values[counts.argmax()]), float(counts.max() / counts.sum())

    k = max(1, int(round(0.05 / dt)))

    def pace(x, window):
        return np.linalg.norm(x[window:] - x[:-window], axis=1) / (window * dt)

    planted_below = PLANTED_BELOW * np.median(pace(hips, w))
    unplanted = (pace(lf, k) > planted_below) & (pace(rf, k) > planted_below)
    flight = float(unplanted.mean())
    longest = run_length = 0
    for is_moving in moving:
        run_length = run_length + 1 if is_moving else 0
        longest = max(longest, run_length)
    sustained = longest * dt
    travel = float(np.median(speed[moving])) if moving.any() else 0.0

    median = float(np.median(speed))
    edge = max(1, len(speed) // 6)
    first, last = np.median(speed[:edge]), np.median(speed[-edge:])
    phase = ""
    if first < IDLE_BELOW and last > 2 * IDLE_BELOW:
        phase = "start"
    elif last < IDLE_BELOW and first > 2 * IDLE_BELOW:
        phase = "stop"

    action = ""
    if np.percentile(speed, 90) < IDLE_BELOW:
        action, why = "idle", "stays in place"
    elif travel < TRAVEL_SPEED or sustained < TRAVEL_SECONDS:
        why = f"moves, but no sustained travel (longest {sustained:.1f}s at {travel:.2f} legs/s)"
    elif steady < STEADY:
        why = f"travels, but keeps changing direction relative to the body ({steady:.0%} one way)"
    elif flight > RUN_ABOVE:
        action, why = "run", f"neither foot planted {flight:.0%} of the time"
    elif flight < WALK_BELOW:
        action, why = "walk", f"a foot planted {1 - flight:.0%} of the time"
    else:
        why = f"walk or run, can't tell (neither foot planted {flight:.0%} of the time)"
    if not action or action == "idle":
        unsure_gait = why.startswith("walk or run")
        direction = direction if unsure_gait else ""
    return Measured(len(data) * dt, median, action, why, direction, phase, steady, skeleton)
