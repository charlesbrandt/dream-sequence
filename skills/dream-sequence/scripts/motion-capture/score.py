#!/usr/bin/env python3
"""Compare captured motion files with the truth written by synth.py.

    score.py <outdir with motions.json> <truth.json> [--json report.json]

Exit code 1 if a limit in LIMITS is broken. Limb directions are compared as
angles, so the two skeletons' different joint placements matter little.
"""
import argparse, itertools, json, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from dreamkit.motion_measure import positions, read_bvh  # noqa: E402

# truth joint -> joint in our BVH (MHR body)
BVH = {"pelvis": "Hips", "neck": "joint_110", "head": "joint_113"}
for side, (ua, la, ha, th, ca, fo) in {"l": (75, 76, 78, 2, 3, 4), "r": (39, 40, 42, 18, 19, 20)}.items():
    BVH |= {f"{k}_{side}": f"joint_{i:03d}" for k, i in
            zip(("sho", "elb", "wri", "hip", "knee", "ankle"), (ua, la, ha, th, ca, fo))}
LIMBS = [("pelvis", "neck")] + [(f"{a}_{s}", f"{b}_{s}") for s in "lr" for a, b in
                                (("sho", "elb"), ("elb", "wri"), ("hip", "knee"), ("knee", "ankle"))]
EDGE = 4  # frames next to an absence are not scored

# Loose limits that catch a broken pipeline, not a quality bar.
LIMITS = {
    "people_missing": 0, "people_extra": 0, "identity_swap_frames_pct": 2.0,
    "presence_accuracy_pct": 95.0,  # this one is a minimum
    "limb_direction_deg_median": 15.0, "heading_deg_median": 15.0,
    "spacing_error_cm_median": 40.0,
    "height_error_cm_worst_person": 25.0,
}


def load_capture(out: Path):
    scene = json.loads((out / "motions.json").read_text())
    people = []
    for p in scene["people"]:
        joints, data, _ = read_bvh(out / f"{p['name']}.bvh")
        cm = positions(joints, data, list(BVH.values()))
        present = np.zeros(scene["frames"], bool)
        for a, b in p["present"]:
            present[a:b + 1] = True
        people.append({"name": p["name"], "present": present,
                       "joints": {k: v / 100 for k, v in zip(BVH, cm)}})
    return people


def load_truth(path: Path):
    t = json.loads(path.read_text())
    return [{"name": p["clip"], "present": np.array(p["present"], bool),
             "joints": {k: np.array(v) for k, v in p["joints"].items()}} for p in t["people"]]


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def angle(a, b):
    return np.degrees(np.arccos(np.clip((unit(a) * unit(b)).sum(-1), -1, 1)))


def core(present):
    keep = present.copy()
    for i in np.flatnonzero(~present):
        keep[max(i - EDGE, 0):i + EDGE + 1] = False
    return keep


def score(got: list, truth: list) -> dict:
    n = min([len(p["present"]) for p in got + truth])
    for p in got + truth:
        p["present"] = p["present"][:n]
        p["joints"] = {k: v[:n] for k, v in p["joints"].items()}

    def gap(g, t):  # mean horizontal distance between pelvises while both are on screen
        both = g["present"] & t["present"]
        if not both.any():
            return 1e3
        return float(np.linalg.norm((g["joints"]["pelvis"] - t["joints"]["pelvis"])[both, :2], axis=1).mean())

    size = min(len(got), len(truth))
    if size == 0:
        raise ValueError("nothing to score")
    pairs = min((list(zip(g, t)) for t in itertools.combinations(range(len(truth)), size)
                 for g in itertools.permutations(range(len(got)), size)),
                key=lambda ps: sum(gap(got[g], truth[t]) for g, t in ps))

    limbs, headings, spacing, place, swaps, both_frames, presence = [], [], [], [], 0, 0, []
    heights = []
    per_person = []
    for g, t in pairs:
        G, T = got[g], truth[t]
        keep = core(T["present"]) & G["present"]
        presence.append((G["present"] == T["present"]).mean())
        mine = np.concatenate([angle(G["joints"][b] - G["joints"][a], T["joints"][b] - T["joints"][a])[keep]
                               for a, b in LIMBS])
        limbs.append(mine)
        ga = G["joints"]["hip_l"] - G["joints"]["hip_r"]
        ta = T["joints"]["hip_l"] - T["joints"]["hip_r"]
        ga[:, 2] = ta[:, 2] = 0
        headings.append(angle(ga, ta)[keep])
        off = np.linalg.norm((G["joints"]["pelvis"] - T["joints"]["pelvis"])[keep, :2], axis=1)
        place.append(off)
        heights.append(np.abs(G["joints"]["pelvis"] - T["joints"]["pelvis"])[keep, 2])
        per_person.append({"got": G["name"], "truth": T["name"],
                           "limb_direction_deg_median": round(float(np.median(mine)), 1),
                           "position_error_cm_median": round(float(np.median(off)) * 100, 1)})
    for (g1, t1), (g2, t2) in itertools.combinations(pairs, 2):
        keep = core(truth[t1]["present"]) & core(truth[t2]["present"]) & got[g1]["present"] & got[g2]["present"]
        gp = [got[i]["joints"]["pelvis"][keep, :2] for i in (g1, g2)]
        tp = [truth[i]["joints"]["pelvis"][keep, :2] for i in (t1, t2)]
        spacing.append(np.linalg.norm((gp[0] - gp[1]) - (tp[0] - tp[1]), axis=1))
        # a swap: exchanging the two would fit this frame clearly better
        kept = np.linalg.norm(gp[0] - tp[0], axis=1) + np.linalg.norm(gp[1] - tp[1], axis=1)
        crossed = np.linalg.norm(gp[0] - tp[1], axis=1) + np.linalg.norm(gp[1] - tp[0], axis=1)
        swaps += int((crossed + 0.3 < kept).sum())
        both_frames += int(keep.sum())

    def med(x):
        x = np.concatenate(x) if x else np.array([])
        return round(float(np.median(x)), 1) if len(x) else None

    cm = lambda v: None if v is None else round(v * 100, 1)
    return {
        "people_truth": len(truth), "people_found": len(got),
        "people_missing": max(len(truth) - len(got), 0), "people_extra": max(len(got) - len(truth), 0),
        "identity_swap_frames_pct": round(100 * swaps / max(both_frames, 1), 1),
        "presence_accuracy_pct": round(100 * float(np.mean(presence)), 1),
        "limb_direction_deg_median": med(limbs),
        "limb_direction_deg_p90": round(float(np.percentile(np.concatenate(limbs), 90)), 1),
        "heading_deg_median": med(headings),
        "spacing_error_cm_median": cm(med_raw(spacing)),
        "position_error_cm_median": cm(med_raw(place)),
        # worst person, so one badly placed body cannot hide behind a good one
        "height_error_cm_worst_person": cm(max((float(np.median(h)) for h in heights if len(h)), default=None)),
        "per_person": per_person,
    }


def med_raw(x):
    x = np.concatenate(x) if x else np.array([])
    return float(np.median(x)) if len(x) else None


def failures(report: dict) -> list[str]:
    bad = []
    for key, limit in LIMITS.items():
        value = report.get(key)
        if value is None:
            continue
        if (value < limit) if key.startswith("presence") else (value > limit):
            bad.append(f"{key} = {value}, limit {limit}")
    return bad


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir", type=Path)
    ap.add_argument("truth", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    report = score(load_capture(a.outdir), load_truth(a.truth))
    report["failures"] = failures(report)
    print(json.dumps(report, indent=1))
    if a.json:
        a.json.write_text(json.dumps(report, indent=1))
    raise SystemExit(1 if report["failures"] else 0)


if __name__ == "__main__":
    main()
