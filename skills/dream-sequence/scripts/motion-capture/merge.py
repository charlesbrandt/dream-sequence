#!/usr/bin/env python3
"""Join the captures of consecutive pieces of one video into one BVH per person.

    merge.py <outdir> <piece-dir> <piece-dir> ... [--same PIECE:person-NN=PIECE:person-NN]
             [--one-person] [--split M:SS ...]

Each piece-dir is a mocap.py output folder, given in time order, of pieces that
follow on from each other (split.py --max) with a camera that did not move. All
must have been processed with the same camera tilt: rerun mocap.py on each with
one --pitch (the finished capture is reused).

People are matched across each join by where they stand and how they are posed.
The leftover step at a join is spread over half a second on each side. Someone
who is off screen at a join gets a new number: tie them to the earlier one with
--same, e.g. --same shot-004:person-01=shot-002:person-02. While a person is
absent their nearest pose is held; motions.json says when they are really there.
Writes BVH only.

--one-person is for footage with only one person in it: every track in every
piece is taken to be them. Where tracks overlap, the longest one wins, and
tracks under two seconds are dropped if there is a longer one. A track that
would fill in for the longest one but teleports (a false or background figure)
is ignored for that stretch. Where a piece starts too far from where the last
one ended, nothing is blended: the jump stays, and motions.json warns of it.

--split ends one BVH and starts the next at that time in the whole video, for a
cut in the footage: person-NN-part1.bvh, -part2.bvh, and so on.
"""
import argparse, json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from dreamkit.motion_measure import read_bvh  # noqa: E402

NEAR = 15          # frames: "present at the join" means seen this close to it
BLEND = 15         # frames on each side that absorb the step
MAX_STEP_CM = 75   # further apart than this at a join is not the same person
JUMP_CM = 40       # hips moving this far in one frame is a tracking fault, not motion
SHORT = 60         # frames; --one-person drops tracks shorter than this


def axis_matrix(axis: int, degrees: np.ndarray) -> np.ndarray:
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    a, b = (axis + 1) % 3, (axis + 2) % 3
    m = np.tile(np.eye(3), (len(degrees), 1, 1))
    m[:, a, a], m[:, a, b], m[:, b, a], m[:, b, b] = c, -s, s, c
    return m


def to_euler(r: np.ndarray, order: list) -> np.ndarray:
    """(frames, 3) degrees such that r = R[order0] @ R[order1] @ R[order2]."""
    i, j, k = order
    sign = 1 if (j - i) % 3 == 1 else -1
    sb = np.clip(sign * r[:, i, k], -1, 1)
    lock = np.abs(sb) > 0.999999
    a = np.where(lock, np.arctan2(sign * r[:, k, j], r[:, j, j]), np.arctan2(-sign * r[:, j, k], r[:, k, k]))
    c = np.where(lock, 0, np.arctan2(-sign * r[:, i, j], r[:, i, i]))
    return np.degrees(np.stack([a, np.arcsin(sb), c], axis=1))


def rotvec(r: np.ndarray) -> np.ndarray:
    angle = np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1))
    if angle < 1e-7:
        return np.zeros(3)
    if np.pi - angle < 1e-3:
        values, vectors = np.linalg.eigh((r + r.T) / 2)
        return angle * vectors[:, values.argmax()]
    v = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    return angle * v / (2 * np.sin(angle))


def from_rotvec(v: np.ndarray) -> np.ndarray:
    """(frames, 3) rotation vectors to (frames, 3, 3)."""
    angle = np.linalg.norm(v, axis=1)
    n = v / np.where(angle > 0, angle, 1)[:, None]
    k = np.zeros((len(v), 3, 3))
    k[:, 0, 1], k[:, 0, 2], k[:, 1, 2] = -n[:, 2], n[:, 1], -n[:, 0]
    k -= k.transpose(0, 2, 1)
    s, c = np.sin(angle)[:, None, None], (1 - np.cos(angle))[:, None, None]
    return np.eye(3) + s * k + c * k @ k


def channel_groups(joint):
    """Columns of a joint's position channels (with axes) and of its rotations."""
    pos, rot = [], []
    for k, name in enumerate(joint.channels):
        (pos if name.lower().endswith("position") else rot).append(("XYZ".index(name[0]), joint.first + k))
    return pos, rot


def rotations(joint, data) -> np.ndarray:
    r = np.tile(np.eye(3), (len(data), 1, 1))
    for axis, column in channel_groups(joint)[1]:
        r = r @ axis_matrix(axis, data[:, column])
    return r


def pose(joints, data, frame: int):
    """World position of every joint in one frame, (joints, 3)."""
    row = data[[frame]]
    pos, rot = [], []
    for j in joints:
        local = j.offset.copy()
        for axis, column in channel_groups(j)[0]:
            local[axis] = row[0, column]
        r = rotations(j, row)[0]
        if j.parent < 0:
            pos.append(local), rot.append(r)
        else:
            pos.append(pos[j.parent] + rot[j.parent] @ local), rot.append(rot[j.parent] @ r)
    return np.array(pos)


def join(joints, a: np.ndarray, b: np.ndarray):
    """Spread the step between a's last frame and b's first over both sides. Edits in place."""
    n = min(BLEND, len(a), len(b))
    if n < 2:
        return
    t = np.arange(1, n + 1) / n
    ramp = 0.5 * t * t * (3 - 2 * t)  # 0 away from the join, one half at it
    for joint in joints:
        positions, turns = channel_groups(joint)
        for _, c in positions:
            step = (a[-1, c] - a[-2, c] + b[1, c] - b[0, c]) / 2  # motion expected in one frame
            error = b[0, c] - a[-1, c] - step
            a[-n:, c] += error * ramp
            b[:n, c] -= error * ramp[::-1]
        if not turns:
            continue
        ra, rb = rotations(joint, a[-n:]), rotations(joint, b[:n])
        step = from_rotvec((rotvec(ra[-1] @ ra[-2].T) + rotvec(rb[1] @ rb[0].T))[None] / 2)[0]
        error = rotvec(rb[0] @ (step @ ra[-1]).T)
        ra = from_rotvec(error * ramp[:, None]) @ ra
        rb = from_rotvec(-error * ramp[::-1, None]) @ rb
        columns, order = [c for _, c in turns], [axis for axis, _ in turns]
        a[-n:, columns] = to_euler(ra, order)
        b[:n, columns] = to_euler(rb, order)


def present(ranges, start: int, stop: int) -> bool:
    return any(lo < stop and hi >= start for lo, hi in ranges)


def load(folder: Path) -> dict:
    scene = json.loads((folder / "motions.json").read_text())
    people = {}
    for p in scene["people"]:
        path = folder / f"{p['name']}.bvh"
        joints, data, dt = read_bvh(path)
        if len(data) != scene["frames"]:
            raise SystemExit(f"{path}: {len(data)} frames, motions.json says {scene['frames']}")
        head = path.read_text().partition("MOTION")[0]
        people[p["name"]] = dict(joints=joints, data=data, dt=dt, head=head, present=p["present"])
    return dict(name=folder.name, frames=scene["frames"], pitch=scene["camera_pitch_deg"],
                warnings=scene["warnings"], people=people)


def hips(joints, data, frame: int) -> np.ndarray:
    return pose(joints, data, frame)[1 if len(joints) > 1 else 0]  # joint 0 is the body's world transform in our files


def one_person(piece: dict) -> None:
    """Combine a piece's tracks into one person. Edits the piece in place."""
    def seen(name):
        return sum(hi - lo + 1 for lo, hi in piece["people"][name]["present"])

    names = sorted(piece["people"], key=seen, reverse=True)
    names = [n for n in names if seen(n) >= SHORT] or names[:1]
    if not names:
        return
    owner = np.full(piece["frames"], -1)
    for k, name in enumerate(names):
        for lo, hi in piece["people"][name]["present"]:
            span = owner[lo:hi + 1]
            span[span < 0] = k
    base = piece["people"][names[0]]
    edges = [0, *(np.flatnonzero(np.diff(owner)) + 1), len(owner)]
    for lo, hi in zip(edges, edges[1:]):
        k = owner[lo]
        if k <= 0:  # nobody, or the longest track
            continue
        path = np.array([hips(base["joints"], piece["people"][names[k]]["data"], f) for f in range(lo, hi)])
        steps = np.linalg.norm(np.diff(path, axis=0), axis=1)
        if steps.max(initial=0) > JUMP_CM:
            print(f"{piece['name']}: ignoring {names[k]} in frames {lo}-{hi - 1}, it jumps {steps.max():.0f} cm in one frame")
            owner[lo:hi] = -1
    known = np.flatnonzero(owner >= 0)
    ranges = []
    for i in known:
        if ranges and i == ranges[-1][1] + 1:
            ranges[-1][1] = int(i)
        else:
            ranges.append([int(i), int(i)])
    # a gap keeps the track seen before it (the first one, at the start)
    owner = owner[known[np.maximum(np.searchsorted(known, np.arange(len(owner)), "right") - 1, 0)]]
    data = np.empty_like(base["data"])
    cuts = [0, *(np.flatnonzero(np.diff(owner)) + 1), len(owner)]
    for lo, hi in zip(cuts, cuts[1:]):
        data[lo:hi] = piece["people"][names[owner[lo]]]["data"][lo:hi]
    for before, cut, after in zip(cuts, cuts[1:], cuts[2:]):
        apart = np.linalg.norm(hips(base["joints"], data, cut) - hips(base["joints"], data, cut - 1))
        print(f"{piece['name']}: track changes at frame {cut}, hips {apart:.0f} cm apart")
        join(base["joints"], data[before:cut], data[cut:after])
    piece["people"] = {"person-01": dict(base, data=data, present=ranges)}


def match(tracks: list, piece: dict, start: int) -> dict:
    """{name in piece: track index} for people who carry on across the join at frame start."""
    found = []
    for name, p in piece["people"].items():
        if not present(p["present"], 0, NEAR):
            continue
        new = pose(p["joints"], p["data"], 0)
        for i, track in enumerate(tracks):
            if not present(track["present"], start - NEAR, start):
                continue
            seg = track["segments"][-1]
            old = pose(p["joints"], seg["data"], -1)
            root = 1 if len(new) > 1 else 0
            apart = np.linalg.norm(new[root] - old[root])
            posed = np.linalg.norm((new - new[root]) - (old - old[root]), axis=1).mean()
            if apart <= MAX_STEP_CM:
                found.append((apart + posed, name, i, apart, posed))
    links = {}
    for _, name, i, apart, posed in sorted(found):
        if name not in links and i not in links.values():
            links[name] = i
            print(f"join at frame {start}: {piece['name']}:{name} continues person-{i + 1:02d} "
                  f"(hips {apart:.0f} cm apart, pose {posed:.0f} cm)")
    return links


def merge(folders: list, out: Path, same: dict, single: bool = False, splits: tuple = ()) -> None:
    pieces = [load(f) for f in folders]
    pitches = [p["pitch"] for p in pieces]
    if max(pitches) - min(pitches) > 0.5:
        listed = ", ".join(f"{p['name']} {p['pitch']}" for p in pieces)
        raise SystemExit(f"the pieces were levelled with different camera tilts ({listed}).\n"
                         "Rerun mocap.py on each with the same --pitch, then merge.")
    tracks, owner, start, jumps = [], {}, 0, []
    for piece in pieces:
        if single:
            one_person(piece)
        links = match(tracks, piece, start)
        far = False
        if single and tracks and piece["people"]:
            p, last = piece["people"]["person-01"], tracks[0]["segments"][-1]["data"]
            apart = np.linalg.norm(hips(p["joints"], p["data"], 0) - hips(p["joints"], last, len(last) - 1))
            far = apart > MAX_STEP_CM
            if far:
                jumps.append(f"{piece['name']}: starts {apart:.0f} cm from where the last piece ended "
                             f"(frame {start}); not blended")
                print(f"join at frame {start}: WARNING: {jumps[-1]}")
            links = {"person-01": 0}
        for name, p in piece["people"].items():
            key = f"{piece['name']}:{name}"
            if key in same:
                if same[key] not in owner:
                    raise SystemExit(f"--same {key}={same[key]}: no such earlier person")
                links[name] = owner[same[key]]
                if any(n != name and i == links[name] for n, i in links.items()):
                    raise SystemExit(f"--same {key}: that person is already matched in {piece['name']}")
            if name not in links:
                tracks.append(dict(joints=p["joints"], head=p["head"], dt=p["dt"], segments=[], present=[],
                                   sources=[]))
                links[name] = len(tracks) - 1
            track = tracks[links[name]]
            if [j.name for j in p["joints"]] != [j.name for j in track["joints"]]:
                raise SystemExit(f"{key}: different skeleton from the earlier pieces")
            data = p["data"].copy()
            last = track["segments"][-1] if track["segments"] else None
            # with one person, a held pose close by is blended into as well
            if (last and last["end"] == start and present(p["present"], 0, NEAR) and not far
                    and (single or present(track["present"], start - NEAR, start))):
                join(track["joints"], last["data"], data)
            track["segments"].append(dict(start=start, end=start + piece["frames"], data=data))
            track["present"] += [[lo + start, hi + start] for lo, hi in p["present"]]
            track["sources"].append(key)
            owner[key] = links[name]
        start += piece["frames"]
    unknown = set(same) - set(owner)
    if unknown:
        raise SystemExit(f"--same: no such person: {', '.join(sorted(unknown))}")

    cuts = [0, *sorted(round(t * 30) for t in splits), start]
    if any(lo >= hi for lo, hi in zip(cuts, cuts[1:])):
        raise SystemExit(f"--split times must differ and fall inside the {start / 30:.1f} s of footage")
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("person-*.bvh"):
        old.unlink()
    report = []
    for number, track in enumerate(tracks, 1):
        full = np.zeros((start, track["segments"][0]["data"].shape[1]))
        filled = 0
        for seg in track["segments"]:  # hold the nearest pose through pieces without this person
            full[filled:seg["start"]] = seg["data"][0] if filled == 0 else full[filled - 1]
            full[seg["start"]:seg["end"]] = seg["data"]
            filled = seg["end"]
        full[filled:] = full[filled - 1]
        ranges = []
        for lo, hi in track["present"]:
            if ranges and lo <= ranges[-1][1] + 1:
                ranges[-1][1] = hi
            else:
                ranges.append([lo, hi])
        name = f"person-{number:02d}"
        files = []
        for part, (lo, hi) in enumerate(zip(cuts, cuts[1:]), 1):
            files.append(f"{name}-part{part}.bvh" if splits else f"{name}.bvh")
            rows = "\n".join(" ".join(f"{v:.6f}" for v in row) for row in full[lo:hi])
            (out / files[-1]).write_text(
                f"{track['head']}MOTION\nFrames: {hi - lo}\nFrame Time: {track['dt']:.6f}\n{rows}\n")
        report.append(dict(name=name, present=ranges, sources=track["sources"], files=files))
    warnings = [f"{p['name']}: {w}" for p in pieces for w in p["warnings"]] + jumps
    (out / "motions.json").write_text(json.dumps(
        dict(fps=30, frames=start, part_starts=cuts[:-1], camera_pitch_deg=pitches[0], people=report, warnings=warnings), indent=1))
    print(f"{sum(len(p['files']) for p in report)} motion file(s), {start} frames, in {out}")


def seconds(text: str) -> float:
    total = 0.0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("pieces", type=Path, nargs="+")
    ap.add_argument("--same", action="append", default=[], metavar="LATER=EARLIER")
    ap.add_argument("--one-person", action="store_true", help="every track is the same person")
    ap.add_argument("--split", action="append", default=[], metavar="M:SS", type=seconds,
                    help="start a new file at this time")
    a = ap.parse_args()
    if a.one_person and a.same:
        raise SystemExit("--one-person already ties everyone together; drop --same")
    if a.outdir.resolve() in [p.resolve() for p in a.pieces]:
        raise SystemExit("outdir must not be one of the pieces")
    merge([p.resolve() for p in a.pieces], a.outdir, dict(s.split("=", 1) for s in a.same), a.one_person, a.split)


if __name__ == "__main__":
    main()
