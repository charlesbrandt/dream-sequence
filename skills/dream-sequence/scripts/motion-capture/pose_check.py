"""Flag unnatural skeleton configurations in posed frames: plain numpy, no Blender needed.

    pose_check.py POSE.npz [--json report.json] [--scale-leg M]

POSE.npz comes from pose_export.py (a rigged .blend or an imported BVH, with its rest pose), or any other
exporter that writes the same arrays: names, parent, rest_head, rest_rot, frames, posed_head, posed_rot.
Bones are found by canonical name (spine_03, clavicle_l, ...) with aliases for CMU/BVH names; a check whose
bones are missing is skipped and listed in the report.

WHAT A CHECK RETURNS (the interface a later solver uses)

    Result.name        check name, e.g. "clavicle_roll:clavicle_l"
    Result.value       per-frame value, same unit as limit (degrees unless the name says otherwise), shape (F,)
    Result.limit       (lo, hi) band the value must stay inside; None for a report-only value
    Result.residual    per frame, signed distance outside the band: 0 inside, value - hi above, value - lo below.
                       NaN where the check cannot answer (e.g. the arm is too low for a scapula ratio).
    Result.flag        per frame bool, residual != 0
    Result.dependents  {canonical bone: weight}: which joints a correction should be spread over
    Result.source      where the limit came from; Result.verified is True only when the value was read at the
                       primary source (no limit in this module is verified at that level yet; see LIMITS)
    Result.detail      optional per-part arrays (for example per joint)

spread(result, frame) turns one frame's residual into a correction per dependent bone:
residual * weight / sum(weight), in the same unit. A solver rotates each bone in `dependents` by that
angle (about the bone's own axis for twist checks, or as a swing for joint checks) and re-runs the checks.

Angles are measured against the rest pose of the same file: delta = rest_local^T @ posed_local, expressed in the
bone's own rest frame, so its Y axis is the bone axis and its twist about Y is the roll about the bone.
"""
import argparse, json, math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# Canonical bone -> names it may have in a file (first match wins). MPFB game_engine names first, then CMU/BVH.
ALIASES = {
    "pelvis": ["pelvis", "Hips"],
    "spine_01": ["spine_01", "LowerBack"],
    "spine_02": ["spine_02", "Spine"],
    "spine_03": ["spine_03", "Spine1"],
    "neck_01": ["neck_01", "Neck1", "Neck"],
    "head": ["head", "Head"],
    "clavicle_l": ["clavicle_l", "LeftShoulder"], "clavicle_r": ["clavicle_r", "RightShoulder"],
    "upperarm_l": ["upperarm_l", "LeftArm"], "upperarm_r": ["upperarm_r", "RightArm"],
    "lowerarm_l": ["lowerarm_l", "LeftForeArm"], "lowerarm_r": ["lowerarm_r", "RightForeArm"],
    "hand_l": ["hand_l", "LeftHand"], "hand_r": ["hand_r", "RightHand"],
    "thigh_l": ["thigh_l", "LeftUpLeg"], "thigh_r": ["thigh_r", "RightUpLeg"],
    "calf_l": ["calf_l", "LeftLeg"], "calf_r": ["calf_r", "RightLeg"],
    "foot_l": ["foot_l", "LeftFoot"], "foot_r": ["foot_r", "RightFoot"],
}

# Every number here, with where it came from. "verified" is True only if the number was read at a primary source
# for this exact quantity. As of 2026-12-31 none is: all come from secondary pages, search snippets, or are proposed.
# Derived limits say how they were derived. Unsourced ones say so.
LIMITS = {
    "clavicle_roll": dict(hi=35.0, sym=True, source="JOSPT 2004 3D study: posterior long-axis rotation 15 to 31 deg during "
                          "elevation (snippet); margin of 4 deg is proposed", verified=False),
    "clavicle_swing": dict(hi=60.0, source="NOT SOURCED as a clavicle figure: scapular upward rotation up to about 60 "
                           "deg in common references, used as the total clavicle swing from rest; proposed", verified=False),
    "girdle_vs_hips": dict(hi=62.0, sym=True, source="derived: lumbar axial 15.3 + thoracic axial 47 per side (anatomystandard, "
                           "secondary page)", verified=False),
    "trunk_yaw": dict(hi=62.0, source="derived: as girdle_vs_hips, chest against pelvis", verified=False),
    "head_yaw": dict(hi=85.0, source="cervical axial rotation 85 per side (anatomystandard, secondary page)",
                     verified=False),
    "axial_lumbar": dict(hi=15.3, source="lumbar axial rotation 15.3 per side (anatomystandard, secondary)",
                         verified=False),
    "axial_thoracic": dict(hi=47.0, source="thoracic axial rotation 47 per side (anatomystandard, secondary)",
                           verified=False),
    "axial_cervical": dict(hi=85.0, source="cervical axial rotation 85 per side (anatomystandard, secondary)",
                           verified=False),
    "swing_lumbar": dict(hi=96.0, source="lumbar flexion 65 + extension 31 (anatomystandard, secondary)",
                         verified=False),
    "swing_thoracic": dict(hi=48.0, source="thoracic flexion 26 + extension 22 (anatomystandard, secondary)",
                           verified=False),
    "swing_cervical": dict(hi=127.0, source="cervical flexion 64 + extension 63 (anatomystandard, secondary)",
                           verified=False),
    "elbow": dict(hi=145.0, source="NOT SOURCED: textbook elbow flexion, proposed", verified=False),
    "scapulohumeral": dict(lo=1.5, hi=3.5, source="Physiopedia / PMC3377910 snippets: arm to scapula about 2.3 to 2.7 "
                           "in vivo; band is proposed", verified=False),
    "self_clearance": dict(source="capsule proxy: penetration beyond the rest pose's own overlap, margin 7.5 mm per metre "
                           "of leg length, proposed", verified=False),
    "jump": dict(hi=30.0, source="NOT SOURCED: largest joint turn per frame at 30 fps, proposed", verified=False),
    "mirror_rest": dict(hi=0.02, source="rig symmetry: mirrored rest joints within 2 percent of leg length (proposed)",
                        verified=False),
}


@dataclass
class Result:
    name: str
    value: np.ndarray
    limit: tuple | None
    residual: np.ndarray
    source: str
    verified: bool
    dependents: dict = field(default_factory=dict)
    detail: dict = field(default_factory=dict)

    @property
    def flag(self):
        return np.nan_to_num(self.residual) != 0

    def summary(self):
        v = self.value[~np.isnan(self.value)]
        stat = (lambda f: float(f(v))) if len(v) else (lambda f: None)
        return {"name": self.name, "limit": self.limit, "max": stat(np.max), "min": stat(np.min),
                "median": stat(np.median), "frames_flagged": int(self.flag.sum()),
                "frames": int(len(self.value)), "source": self.source, "verified": self.verified}


class Pose:
    """Rest pose and posed frames of one armature, by canonical bone name where it has one."""

    def __init__(self, names, parent, rest_head, rest_rot, frames, posed_head, posed_rot):
        self.names = [str(n) for n in names]
        self.parent = np.asarray(parent, int)
        self.rest_head = np.asarray(rest_head, float)
        self.rest_rot = np.asarray(rest_rot, float)
        self.frames = np.asarray(frames)
        self.posed_head = np.asarray(posed_head, float)
        self.posed_rot = np.asarray(posed_rot, float)
        self.F, self.B = self.posed_head.shape[:2]
        self.byname = {n: i for i, n in enumerate(self.names)}
        self.canon = {}
        for c, options in ALIASES.items():
            for o in options:
                if o in self.byname:
                    self.canon[c] = self.byname[o]
                    break

    @classmethod
    def load(cls, path):
        d = np.load(path)
        return cls(d["names"], d["parent"], d["rest_head"], d["rest_rot"], d["frames"], d["posed_head"],
                   d["posed_rot"])

    def has(self, *names):
        return all(n in self.canon for n in names)

    def i(self, name):
        return self.canon[name]

    def leg(self):
        return float(np.linalg.norm(self.rest_head[self.i("thigh_l")] - self.rest_head[self.i("foot_l")]))


# ---- rotation maths -------------------------------------------------------------------------------------------

def quat(R):
    """Unit quaternions (w, x, y, z) from rotation matrices (..., 3, 3), w >= 0. Shepperd's method."""
    R = np.asarray(R, float)
    sh = R.shape[:-2]
    R = R.reshape(-1, 3, 3)
    tr = R[:, 0, 0] + R[:, 1, 1] + R[:, 2, 2]
    q = np.zeros((R.shape[0], 4))
    c0 = tr > 0
    s = np.sqrt(np.maximum(tr + 1, 1e-12)) * 2
    q[c0] = np.stack([0.25 * s, (R[:, 2, 1] - R[:, 1, 2]) / s, (R[:, 0, 2] - R[:, 2, 0]) / s,
                      (R[:, 1, 0] - R[:, 0, 1]) / s], 1)[c0]
    c1 = ~c0 & (R[:, 0, 0] > R[:, 1, 1]) & (R[:, 0, 0] > R[:, 2, 2])
    s = np.sqrt(np.maximum(1 + R[:, 0, 0] - R[:, 1, 1] - R[:, 2, 2], 1e-12)) * 2
    q[c1] = np.stack([(R[:, 2, 1] - R[:, 1, 2]) / s, 0.25 * s, (R[:, 0, 1] + R[:, 1, 0]) / s,
                      (R[:, 0, 2] + R[:, 2, 0]) / s], 1)[c1]
    c2 = ~c0 & ~c1 & (R[:, 1, 1] > R[:, 2, 2])
    s = np.sqrt(np.maximum(1 + R[:, 1, 1] - R[:, 0, 0] - R[:, 2, 2], 1e-12)) * 2
    q[c2] = np.stack([(R[:, 0, 2] - R[:, 2, 0]) / s, (R[:, 0, 1] + R[:, 1, 0]) / s, 0.25 * s,
                      (R[:, 1, 2] + R[:, 2, 1]) / s], 1)[c2]
    c3 = ~c0 & ~c1 & ~c2
    s = np.sqrt(np.maximum(1 + R[:, 2, 2] - R[:, 0, 0] - R[:, 1, 1], 1e-12)) * 2
    q[c3] = np.stack([(R[:, 1, 0] - R[:, 0, 1]) / s, (R[:, 0, 2] + R[:, 2, 0]) / s,
                      (R[:, 1, 2] + R[:, 2, 1]) / s, 0.25 * s], 1)[c3]
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    q[q[:, 0] < 0] *= -1
    return q.reshape(sh + (4,))


def swing_twist_y(R):
    """(swing, twist) in degrees for rotations R (..., 3, 3) about the local Y axis (the bone axis).

    twist is the signed roll about Y; swing is the total angle of the rest of the rotation.
    """
    q = quat(R)
    w, x, y, z = (q[..., k] for k in range(4))
    twist = np.degrees(2 * np.arctan2(y, w))
    twist = (twist + 180) % 360 - 180
    swing = np.degrees(2 * np.arctan2(np.sqrt(x * x + z * z), np.abs(w)))
    return swing, twist


def geodesic(R):
    """Total angle of a rotation in degrees."""
    q = quat(R)
    return np.degrees(2 * np.arctan2(np.linalg.norm(q[..., 1:], axis=-1), np.abs(q[..., 0])))


def wrap(a):
    return (a + 180) % 360 - 180


def excess(value, lo=None, hi=None):
    """Signed distance outside [lo, hi]: 0 inside, NaN stays NaN."""
    r = np.zeros_like(value, dtype=float)
    if hi is not None:
        r = np.where(value > hi, value - hi, r)
    if lo is not None:
        r = np.where(value < lo, value - lo, r)
    return np.where(np.isnan(value), np.nan, r)


def make(name, value, key, dependents, detail=None, lo=None, hi=None):
    spec = LIMITS[key]
    lo = spec.get("lo", lo)
    hi = spec.get("hi", hi)
    if spec.get("sym"):          # a signed value must stay inside [-hi, hi]
        lo = -hi
    limit = None if lo is None and hi is None else (lo, hi)
    return Result(name, np.asarray(value, float), limit, excess(np.asarray(value, float), lo, hi),
                  spec["source"], spec["verified"], dependents, detail or {})


# ---- the checks --------------------------------------------------------------------------------------------------

def deltas(p):
    """Rotation of each bone from rest, in its own rest frame: (F, B, 3, 3). Its Y axis is the bone axis."""
    R0, Rt, par = p.rest_rot, p.posed_rot, p.parent
    rel0 = np.empty_like(R0)
    relt = np.empty_like(Rt)
    for i in range(p.B):
        if par[i] < 0:
            rel0[i] = R0[i]
            relt[:, i] = Rt[:, i]
        else:
            rel0[i] = R0[par[i]].T @ R0[i]
            relt[:, i] = np.swapaxes(Rt[:, par[i]], -1, -2) @ Rt[:, i]
    return np.swapaxes(rel0, -1, -2)[None] @ relt


def heading(R, i, axis=0):
    """Heading of a bone's local axis in the XY plane (degrees), per frame, and at rest."""
    v = R[:, i, :, axis]
    return np.degrees(np.arctan2(v[:, 1], v[:, 0]))


def check_clavicle_roll(p, D, side):
    c = p.i(f"clavicle_{side}")
    _, twist = swing_twist_y(D[:, c])
    return make(f"clavicle_roll:clavicle_{side}", twist, "clavicle_roll",
                {f"clavicle_{side}": 1.0, "spine_03": 0.5})


def check_clavicle_swing(p, D, side):
    """Total swing of the clavicle from rest: the girdle moving about the chest, not its roll about the bone."""
    c = p.i(f"clavicle_{side}")
    return make(f"clavicle_swing:clavicle_{side}", swing_twist_y(D[:, c])[0], "clavicle_swing",
                {f"clavicle_{side}": 1.0, "spine_03": 0.5})


def check_girdle_vs_hips(p):
    """Shoulder line (upper arm joints) against hip line (thighs), change from rest, folded to [-90, 90]."""
    def line(a, b, pos):
        v = pos[..., p.i(a), :2] - pos[..., p.i(b), :2]
        return np.degrees(np.arctan2(v[..., 1], v[..., 0]))
    shoulder = line("upperarm_l", "upperarm_r", p.posed_head)
    hips = line("thigh_l", "thigh_r", p.posed_head)
    rest_shoulder = line("upperarm_l", "upperarm_r", p.rest_head)
    rest_hips = line("thigh_l", "thigh_r", p.rest_head)
    dev = wrap((shoulder - hips) - (rest_shoulder - rest_hips))
    dev = ((dev + 90) % 180) - 90          # a line has no direction
    return make("girdle_vs_hips", dev, "girdle_vs_hips",
                {"clavicle_l": 1.0, "clavicle_r": 1.0, "spine_03": 0.5, "spine_02": 0.25})


def check_trunk_yaw(p, R):
    """Chest heading against pelvis heading, change from rest."""
    chest = heading(R, p.i("spine_03"))
    pelvis = heading(R, p.i("pelvis"))
    rest = (np.degrees(np.arctan2(p.rest_rot[p.i("spine_03"), 1, 0], p.rest_rot[p.i("spine_03"), 0, 0]))
            - np.degrees(np.arctan2(p.rest_rot[p.i("pelvis"), 1, 0], p.rest_rot[p.i("pelvis"), 0, 0])))
    v = wrap(chest - pelvis - rest)
    return make("trunk_yaw", np.abs(v), "trunk_yaw", {"spine_03": 1.0, "spine_02": 0.5, "spine_01": 0.5})


def check_head_yaw(p, R):
    """Head heading against chest heading, change from rest, unsigned."""
    head = heading(R, p.i("head"))
    chest = heading(R, p.i("spine_03"))
    rest = (np.degrees(np.arctan2(p.rest_rot[p.i("head"), 1, 0], p.rest_rot[p.i("head"), 0, 0]))
            - np.degrees(np.arctan2(p.rest_rot[p.i("spine_03"), 1, 0], p.rest_rot[p.i("spine_03"), 0, 0])))
    return make("head_yaw", np.abs(wrap(head - chest - rest)), "head_yaw",
                {"head": 1.0, "neck_01": 1.0, "spine_03": 0.25})


def check_axial(p, D):
    """Twist about each bone's own axis, summed over the segments that share one published range."""
    out = []
    groups = (("axial_lumbar", ("spine_01", "spine_02")), ("axial_thoracic", ("spine_03",)),
              ("axial_cervical", ("neck_01", "head")))
    for key, bones in groups:
        if not p.has(*bones):
            continue
        twist = sum(swing_twist_y(D[:, p.i(b)])[1] for b in bones)
        out.append(make(f"{key}", np.abs(twist), key, {b: 1.0 for b in bones}))
    return out


def check_swing(p, D):
    """Total bend of a segment away from rest (flexion, extension and lateral bend together)."""
    out = []
    for key, bone in (("swing_lumbar", "spine_02"), ("swing_thoracic", "spine_03"), ("swing_cervical", "neck_01")):
        if p.has(bone):
            out.append(make(key, swing_twist_y(D[:, p.i(bone)])[0], key, {bone: 1.0}))
    return out


def check_elbow(p, D):
    out = []
    for s in "lr":
        if p.has(f"lowerarm_{s}"):
            out.append(make(f"elbow:lowerarm_{s}", swing_twist_y(D[:, p.i(f"lowerarm_{s}")])[0], "elbow",
                            {f"lowerarm_{s}": 1.0}))
    return out


def check_scapulohumeral(p, D):
    """Arm elevation over clavicle elevation. The clavicle's swing stands in for the scapula's upward rotation,
    which is a proxy and not validated. Only frames with the arm above 30 deg and the clavicle above 3 deg count."""
    out = []
    for s in "lr":
        if not p.has(f"upperarm_{s}", f"clavicle_{s}"):
            continue
        arm = geodesic(D[:, p.i(f"upperarm_{s}")])
        clav = swing_twist_y(D[:, p.i(f"clavicle_{s}")])[0]
        ratio = np.where((arm > 30) & (clav > 3), arm / np.maximum(clav, 1e-6), np.nan)
        out.append(make(f"scapulohumeral:{s}", ratio, "scapulohumeral",
                        {f"clavicle_{s}": 1.0, f"upperarm_{s}": 0.3},
                        detail={"arm_deg": arm, "clavicle_deg": clav}))
    return out


def _seg_seg(P1, Q1, P2, Q2):
    """Closest distance between segments P1Q1 and P2Q2 for each frame (clamped solve, vectorised)."""
    d1, d2, r = Q1 - P1, Q2 - P2, P1 - P2
    a = (d1 * d1).sum(-1)
    e = (d2 * d2).sum(-1)
    f = (d2 * r).sum(-1)
    c = (d1 * r).sum(-1)
    b = (d1 * d2).sum(-1)
    den = a * e - b * b
    s = np.clip(np.where(den > 1e-12, (b * f - c * e) / np.maximum(den, 1e-12), 0.0), 0, 1)
    t = (b * s + f) / np.maximum(e, 1e-12)
    tc = np.clip(t, 0, 1)
    s = np.clip(np.where(t != tc, (b * tc - c) / np.maximum(a, 1e-12), s), 0, 1)
    return np.linalg.norm((P1 + d1 * s[:, None]) - (P2 + d2 * tc[:, None]), axis=-1)


def check_self_clearance(p):
    """Torso axis (pelvis to neck) against each upper arm and forearm axis, as capsules.

    value is the surface clearance in metres (negative = the capsules overlap). The rest pose's own overlap is the
    baseline; the limit is that baseline minus a margin, so only penetration the rest pose does not have is flagged.
    """
    need = ("pelvis", "neck_01")
    if not p.has(*need):
        return []
    L = p.leg()
    torso = (p.posed_head[:, p.i("pelvis")], p.posed_head[:, p.i("neck_01")])
    rest_torso = (p.rest_head[p.i("pelvis")], p.rest_head[p.i("neck_01")])
    r_torso = 0.11 * L
    out = []
    for s in "lr":
        for part, end in (("upperarm", "lowerarm"), ("lowerarm", "hand")):
            a, b = f"{part}_{s}", f"{end}_{s}"
            if not p.has(a, b):
                continue
            radius = r_torso + 0.05 * L
            arm = (p.posed_head[:, p.i(a)], p.posed_head[:, p.i(b)])
            value = _seg_seg(*torso, *arm) - radius
            rest_clear = _seg_seg(*(np.asarray(x)[None] for x in rest_torso),
                                  *(np.asarray(p.rest_head[p.i(n)])[None] for n in (a, b))) - radius
            base = float(rest_clear[0])
            lo = min(base, 0.0) - 0.075 * 0.1 * L
            out.append(Result(f"self_clearance:{a}", value, (lo, None), excess(value, lo=lo),
                              LIMITS["self_clearance"]["source"], False,
                              {a: 1.0, f"clavicle_{s}": 0.5, "spine_02": 0.5}, {"rest_clearance_m": base}))
    return out


def check_mirror_rest(p):
    """Static: the rest pose mirrored left to right, worst pair in metres per leg length. Rig fault, not a pose."""
    worst = 0.0
    for a, b in (("clavicle_l", "clavicle_r"), ("upperarm_l", "upperarm_r"), ("thigh_l", "thigh_r")):
        if p.has(a, b):
            ha, hb = p.rest_head[p.i(a)], p.rest_head[p.i(b)]
            worst = max(worst, float(np.linalg.norm(ha - np.array([-hb[0], hb[1], hb[2]]))))
    return make("mirror_rest", np.full(p.F, worst / p.leg()), "mirror_rest", {})


def check_jumps(p, D):
    """Largest turn of any mapped bone between consecutive frames (degrees per frame), with each bone in detail."""
    if p.F < 2:
        return []
    mapped = sorted(set(p.canon.values()))
    deg = np.zeros((p.F - 1, p.B))
    for i in mapped:
        deg[:, i] = geodesic(np.swapaxes(D[:-1, i], -1, -2) @ D[1:, i])
    worst = deg[:, mapped].max(1)
    detail = {p.names[i]: deg[:, i] for i in mapped}
    # a jump is the joint that moved most; the solver can spread it over that bone
    where = np.array(mapped)[deg[:, mapped].argmax(1)]
    result = make("jump", np.concatenate([[np.nan], worst]), "jump", {}, detail=detail)
    result.detail["bone_at_max"] = [p.names[i] for i in where]
    return [result]


def run_all(p):
    """Every check this file has, on one pose. Returns (results, skipped)."""
    if p.F == 0:
        raise ValueError("no frames")
    D = deltas(p)
    R = p.posed_rot
    results, skipped = [], []
    for s in "lr":
        if p.has(f"clavicle_{s}"):
            results.append(check_clavicle_roll(p, D, s))
            results.append(check_clavicle_swing(p, D, s))
        else:
            skipped.append(f"clavicle_roll:{s}")
    if p.has("upperarm_l", "upperarm_r", "thigh_l", "thigh_r"):
        results.append(check_girdle_vs_hips(p))
    else:
        skipped.append("girdle_vs_hips")
    if p.has("spine_03", "pelvis"):
        results.append(check_trunk_yaw(p, R))
    else:
        skipped.append("trunk_yaw")
    if p.has("head", "spine_03"):
        results.append(check_head_yaw(p, R))
    else:
        skipped.append("head_yaw")
    results += check_axial(p, D)
    results += check_swing(p, D)
    results += check_elbow(p, D)
    results += check_scapulohumeral(p, D)
    results += check_self_clearance(p)
    results.append(check_mirror_rest(p))
    results += check_jumps(p, D)
    return results, skipped


def spread(result, frame):
    """Correction per dependent bone for one frame: residual * weight / sum(weight), in the result's unit."""
    r = result.residual[frame]
    if np.isnan(r) or r == 0 or not result.dependents:
        return {}
    total = sum(result.dependents.values())
    return {b: float(r * w / total) for b, w in result.dependents.items()}


def report(results, skipped):
    rows = [r.summary() for r in results]
    return {"checks": rows, "skipped": skipped,
            "flagged_checks": [r["name"] for r in rows if r["frames_flagged"] > 0]}


def failures(results):
    """One line per check with a limit that has frames outside it. Report-only values (no limit) are skipped."""
    bad = []
    for r in results:
        if r.limit is None or not r.flag.any():
            continue
        n = int(r.flag.sum())
        worst = float(np.nanmax(np.abs(r.residual)))
        bad.append(f"{r.name}: {n}/{len(r.value)} frames outside {r.limit}, worst excess {worst:.2f} ({r.source})")
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pose", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    p = Pose.load(a.pose)
    results, skipped = run_all(p)
    rep = report(results, skipped)
    print(json.dumps(rep, indent=1, default=float))
    if a.json:
        a.json.write_text(json.dumps(rep, indent=1, default=float))


if __name__ == "__main__":
    main()
