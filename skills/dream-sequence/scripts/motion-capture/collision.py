"""Body collisions in a posed MPFB rig, frame by frame: hands and forearms through the torso, head, thighs and the other
arm, and the two thighs through each other (groin). Runs inside Blender (bpy, mathutils, numpy).

    import collision
    result = collision.run(body_obj, rig_obj, frames=range(1, 121))
    print(collision.summary(result))

How it measures. A source is a set of body vertices: a hand (with fingers) or a forearm of one side, or a leg (thigh and
calf) of one side. Each is tested against a closed surface made of the rest of the body: for an arm, the body with that
side's whole arm removed (so the arm never meets itself, and the wrist and elbow joints are not counted); for a leg, the
other leg. A nearest-triangle query gives each source vertex its distance to that surface, and the sign comes from the
outward normal of the nearest triangle. Depth is the distance for a vertex inside the surface, in mm. The category of the
nearest triangle names the part it is in (torso, legs, arm_other, head), so a pair is "hand_l vs torso" and so on.

Fast motion. A vertex can cross a thin part between two frames (a hand swinging through the hip). A vertex outside at
both frame ends that gets deep in between is a pass-through; two rules decide this.

The rule is chosen by cfg["tunnel"].

"chord" (the first version; pass it to reproduce its numbers). A source vertex outside at both frame ends is tested against
the straight segment between its two positions. Two or more surface hits on that segment make a pass-through, whose
depth is the distance between the first and last hit. A straight chord can cut through a convex part that the real
motion goes around (a hand swinging round the hip), and it can miss an entry whose path curves in, so it is no longer the
default.

"substep" (the default). The same vertex is tested at N-1 in-between poses of the interval, t = i/N. Each
pose is Blender's own evaluation at that sub-frame, so the keyed rotations (Blender's F-curve interpolation of each
quaternion component, not a slerp), the root and the shape keys are at the values Blender plays between keys. The
depth is the deepest signed distance the vertex reaches at any of those poses, the pass-through depth (mm) in the same
sense as a frame depth. It is counted when it is at least fail_mm, with the same min_verts rule per frame. The chord of
the same vertex is logged beside it (chord_mm) for comparison. No chord prefilter is used: every vertex outside at both
ends is tested, so the chord cannot hide an entry. Limit: the poses are sampled, so an object thinner than about one
sub-interval of the vertex's travel can fall between samples.

Resting contact: depths up to contact_mm are not counted. A frame fails a pair when at least min_verts vertices of it are
deeper than fail_mm (one vertex is noise). A pass-through counts as a deep vertex when its depth (the chord, under "chord") is at least fail_mm,
and fails the frame the same way (min_verts such vertices). The upper arm is not in the check: its root is inside the torso
by design (the shoulder joint), and armchest.py measures it.

Known answers (character-lab avatar/motion-check/validate.py): rest and arms out pass; a hand on the thigh at touching
distance passes (gap 3 mm); the same arm hung 8 degrees further in, or at 0 into the hip (81 mm), fails; a 9 cm plate
swept across the hips between two frames fails as a pass-through. The clips are checked by eye on their flagged frames.
"""
import numpy as np

FINGERS = ("index", "middle", "ring", "pinky", "thumb")
TORSO_BONES = ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "clavicle")
HEAD_BONES = ("head", "eye")
DMAX_M = 0.10            # a vertex farther than this from the surface is not in contact, and its sign is not used
DEFAULTS = dict(contact_mm=5.0, fail_mm=10.0, min_verts=5, tunnel="substep", substeps=4)
TUNNEL_RULES = ("chord", "substep")
CATEGORIES = ("torso", "legs", "arm_other", "head")


# ---- names ----------------------------------------------------------------------------------------------------------

def bone_side(bone):
    """'l' or 'r' for a side-suffixed bone, else None."""
    return bone[-1] if bone and bone[-2:] in ("_l", "_r") else None


def arm_bone(bone):
    """True for an arm bone: upper arm, lower arm, hand and fingers."""
    if not bone:
        return False
    if bone.startswith(("upperarm_", "lowerarm_", "hand_")):
        return True
    return bone.split("_")[0] in FINGERS and bone_side(bone) is not None


def leg_bone(bone):
    return bool(bone) and bone.startswith(("thigh_", "calf_"))


def bone_kind(bone):
    """kind of a bone: arm, legs, torso, head, or None for everything else (feet, helpers)."""
    if not bone:
        return None
    if arm_bone(bone):
        return "arm"
    if leg_bone(bone):
        return "legs"
    if bone.startswith(TORSO_BONES):
        return "torso"
    if bone.startswith(HEAD_BONES):
        return "head"
    return None


def other(side):
    return "r" if side == "l" else "l"


def category(bone, side):
    """Category of a vertex's bone as seen from a source on `side`: torso, legs, arm_other, head, or None (own arm,
    or not a body part this check uses)."""
    kind = bone_kind(bone)
    if kind == "arm":
        return "arm_other" if bone_side(bone) != side else None
    return kind


# ---- pure logic (no Blender): tested without bpy ---------------------------------------------------------------------

def frame_verdict(depths_mm, contact_mm=5.0, fail_mm=10.0, min_verts=5):
    """Pass or fail for one pair on one frame from its vertices' depths (mm, 0 outside)."""
    d = np.asarray(depths_mm, float)
    if d.size == 0:
        return dict(max_mm=0.0, n_over_contact=0, n_over_fail=0, fail=False)
    deep = int(np.sum(d > fail_mm))
    return dict(max_mm=float(d.max()), n_over_contact=int(np.sum(d > contact_mm)), n_over_fail=deep,
                fail=deep >= min_verts)


def runs(flags):
    """Contiguous ranges of True in a sequence of (frame, flag) pairs, as (first, last) frames."""
    out, start, last = [], None, None
    for f, flag in flags:
        if flag and start is None:
            start = f
        if not flag and start is not None:
            out.append((start, last))
            start = None
        last = f
    if start is not None:
        out.append((start, last))
    return out


def interval_worst(depths_mm):
    """Substep rule, per vertex: depths_mm is (S, m), depth (mm, 0 outside) of m vertices at S in-between poses of a
    frame interval. Returns (deepest depth over the poses, index of the pose where it is)."""
    d = np.asarray(depths_mm, float)
    if d.ndim != 2 or d.shape[1] == 0:
        return np.zeros(0), np.zeros(0, dtype=int)
    k = np.argmax(d, axis=0)
    return d[k, np.arange(d.shape[1])], k


def chord_mm(hits_m):
    """Depth of a pass-through from its surface hits (metres, in order along the segment): the distance between the
    first and last hit in mm. Fewer than two hits is not a pass-through, so 0."""
    if len(hits_m) < 2:
        return 0.0
    return float(np.linalg.norm(np.asarray(hits_m[-1]) - np.asarray(hits_m[0]))) * 1000.0


def summary(result):
    """A readable text summary of run()'s result."""
    cfg = result["config"]
    lo, hi = result["frame_range"]
    lines = [f"collision check: {result['n_frames']} frames ({lo}-{hi}), {result['seconds']:.1f} s;"
             f" fail when {cfg['min_verts']}+ vertices are over {cfg['fail_mm']:g} mm (or a pass-through of that size);"
             f" contact to {cfg['contact_mm']:g} mm is allowed"]
    for name, p in result["pairs"].items():
        if p["fail_runs"]:
            spans = ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in p["fail_runs"])
            state = f"FAIL frames {spans}"
        elif p["max_mm"] > cfg["contact_mm"]:
            state = "pass (over contact, under fail)"
        else:
            state = "pass"
        gap = p["min_gap_mm"] if np.isfinite(p["min_gap_mm"]) else float("nan")
        lines.append(f"  {name:28s} max {p['max_mm']:6.1f} mm at frame {p['max_frame']:>4} {p['max_bone']:>10s}"
                     f" closest gap {gap:7.1f} mm; {state}")
        if p["tunnels"]:
            lines.append(f"    pass-through between frames: {len(p['tunnels'])}, largest {p['tunnel_max_mm']:.1f} mm"
                         f" at frame {p['tunnel_frame']}")
    lines.append(f"  pairs failing: {sum(1 for p in result['pairs'].values() if p['fail_runs'])} of {len(result['pairs'])}")
    return "\n".join(lines)


# ---- Blender side ----------------------------------------------------------------------------------------------------

def _vertex_bones(obj, bone_names):
    """Per base vertex: the bone (among bone_names) with the largest weight, or None."""
    gname = {g.index: g.name for g in obj.vertex_groups}
    wanted = set(bone_names)
    out = [None] * len(obj.data.vertices)
    best = [0.0] * len(obj.data.vertices)
    for i, v in enumerate(obj.data.vertices):
        for g in v.groups:
            n = gname.get(g.group)
            if n in wanted and g.weight > best[i]:
                out[i], best[i] = n, g.weight
    return out


def _kept_base_indices(obj):
    """Base vertex indices that survive the MASK modifier (evaluated mesh order), or all of them."""
    masks = [m for m in obj.modifiers if m.type == "MASK"]
    if not masks or masks[0].vertex_group not in obj.vertex_groups:
        return list(range(len(obj.data.vertices)))
    m = masks[0]
    g = obj.vertex_groups[m.vertex_group].index
    kept = []
    for i, v in enumerate(obj.data.vertices):
        w = max([x.weight for x in v.groups if x.group == g] or [0.0])
        if (w > m.threshold) != m.invert_vertex_group:
            kept.append(i)
    return kept


def _evaluate(obj):
    """World-space vertex positions (N, 3) and triangles (T, 3) of obj's evaluated mesh at the current frame."""
    import bpy
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        n = len(me.vertices)
        co = np.empty(n * 3)
        me.vertices.foreach_get("co", co)
        me.calc_loop_triangles()
        nt = len(me.loop_triangles)
        tri = np.empty(nt * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("vertices", tri)
    finally:
        ev.to_mesh_clear()
    M = np.array(obj.matrix_world, dtype=float)
    W = co.reshape(n, 3) @ M[:3, :3].T + M[:3, 3]
    return W, tri.reshape(nt, 3)


def _tri_normals(W, tri):
    a, b, c = W[tri[:, 0]], W[tri[:, 1]], W[tri[:, 2]]
    n = np.cross(b - a, c - a)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def _signed(bvh, normals, p):
    """(signed distance in m, face index) of point p from a surface: negative inside. A point beyond DMAX_M is outside."""
    loc, nrm, fi, dist = bvh.find_nearest(p)
    if loc is None:
        return np.inf, -1
    s = float(np.dot(p - np.asarray(loc), normals[fi]))
    sd = dist if s >= 0 else -dist
    if dist > DMAX_M:
        sd = dist
    return sd, fi


def _crossing_hits(bvh, p0, p1, max_hits=6):
    """(surface point, face index) of each hit on the segment p0 -> p1, in order along it."""
    seg = p1 - p0
    length = float(np.linalg.norm(seg))
    if length < 1e-9:
        return []
    d = seg / length
    hits, o, left = [], np.asarray(p0, float), length
    for _ in range(max_hits):
        loc, nrm, fi, t = bvh.ray_cast(o, d, left)
        if loc is None:
            break
        loc = np.asarray(loc, float)
        hits.append((loc, fi))
        step = float(np.linalg.norm(loc - o))
        o = loc + d * 1e-5
        left -= step + 1e-5
        if left <= 0:
            break
    return hits


def run(body, rig, frames=None, cfg=None, sides=("l", "r"), progress=None, extra=(), capture=()):
    """Check body's vertices against the other parts of body over frames. body: the mesh object (its MASK on the 'body'
    group is honoured); rig: its armature. extra: (name, object) pairs tested as whole sources against the body (for a
    prop, or a test plate that crosses the body between frames). capture: frames for which the per-vertex depths are
    kept in result["captured"][frame][source] = (vertex indices, depths mm, category); the scene is left at the last
    frame. Vertex indices are the evaluated mesh's (the body's kept vertices, in base order).

    cfg["tunnel"] selects the pass-through rule between two frames (see the module docstring): "substep" (the default,
    in-between poses from Blender's own evaluation at sub-frames) or "chord" (the rule of the first version).
    cfg["substeps"] is the number of sub-intervals per frame for "substep" (default 4); a gap of several frames between
    two checked frames gets that many for each frame of the gap.

    Returns a dict: pairs (per pair: max depth, frame and bone; fail frames and runs; pass-throughs), per_frame (one
    {pair: verdict} row per frame), config, n_frames, frame_range, seconds, fail_frames_total.
    """
    import time
    import bpy
    from mathutils.bvhtree import BVHTree
    c = dict(DEFAULTS)
    c.update(cfg or {})
    if c["tunnel"] not in TUNNEL_RULES:
        raise ValueError(f"tunnel rule {c['tunnel']!r} is not one of {TUNNEL_RULES}")
    if c["tunnel"] == "substep" and int(c["substeps"]) < 2:
        raise ValueError("substeps must be 2 or more")
    sc = bpy.context.scene
    frames = list(frames) if frames is not None else list(range(sc.frame_start, sc.frame_end + 1))
    bones = list(rig.data.bones.keys())
    dom = _vertex_bones(body, bones)
    kept = _kept_base_indices(body)
    dom_ev = [dom[i] for i in kept]
    if len(dom_ev) != len(kept):
        raise RuntimeError("mask mismatch")
    # surfaces: ("arm", s) = body without side s's arm; ("legs", s) = the thigh and calf of side s, as a tube
    surfaces = {("all",): dict(own=np.zeros(len(dom_ev), dtype=bool))}
    for s in sides:
        own = np.array([arm_bone(b) and bone_side(b) == s for b in dom_ev])
        surfaces[("arm", s)] = dict(own=own)
        legs = np.array([leg_bone(b) and bone_side(b) == s for b in dom_ev])
        surfaces[("legs", s)] = dict(own=legs)
    # sources: hand (fingers too) and forearm of each side, and the leg of each side against the other leg
    sources = []
    for s in sides:
        o = other(s)
        sources.append(dict(name=f"hand_{s}", surf=("arm", s),
                            idx=np.array([i for i, b in enumerate(dom_ev) if arm_bone(b) and bone_side(b) == s and
                                          (b.startswith("hand_") or b.split("_")[0] in FINGERS)], dtype=int)))
        sources.append(dict(name=f"forearm_{s}", surf=("arm", s),
                            idx=np.array([i for i, b in enumerate(dom_ev) if b and b.startswith("lowerarm_")
                                          and bone_side(b) == s], dtype=int)))
        sources.append(dict(name=f"legs_{s}", surf=("legs", o),
                            idx=np.array([i for i, b in enumerate(dom_ev) if leg_bone(b) and bone_side(b) == s],
                                         dtype=int)))
    for name, obj in extra:
        n = len(_evaluate(obj)[0])
        sources.append(dict(name=name, surf=("all",), obj=obj, idx=np.arange(n)))
    # the pairs this run reports: every category a source's nearest surface can name
    pair_names = []
    for src in sources:
        if src["surf"][0] == "legs":
            pair_names.append(_pair_name(src, "legs"))
        else:
            pair_names += [_pair_name(src, cat) for cat in CATEGORIES]
    out = {n: dict(max_mm=0.0, max_frame=frames[0], max_bone="", min_gap_mm=np.inf, min_gap_frame=None,
                   fail_frames=set(), tunnel_count={}, tunnels=[], tunnel_max_mm=0.0, tunnel_frame=None)
           for n in pair_names}

    def build(W, tri, normals):
        """A BVH per surface for one pose (the face masks and categories are set on the first frame)."""
        built = {}
        for key, sf in surfaces.items():
            if "keep" not in sf:
                if key[0] == "arm":
                    keep = ~sf["own"][tri].any(axis=1)
                elif key[0] == "legs":
                    keep = sf["own"][tri].all(axis=1)
                else:
                    keep = np.ones(len(tri), dtype=bool)
                sf["keep"] = keep
                sf["cat"] = np.array([_face_category(dom_ev, tri[j], key) for j in np.nonzero(keep)[0]], dtype=object)
            keep = sf["keep"]
            bvh = BVHTree.FromPolygons(W.tolist(), tri[keep].tolist(), all_triangles=False)
            built[key] = (bvh, normals[keep], sf["cat"])
        return built

    def measure(src, bvh, nrm, Ws):
        """Signed depth (mm, inside positive) and nearest-face index of each source vertex against one surface."""
        idx = src["idx"]
        sd = np.zeros(len(idx))
        dep = np.zeros(len(idx))
        fis = np.zeros(len(idx), dtype=int)
        for j, vi in enumerate(idx):
            d, fi = _signed(bvh, nrm, Ws[vi])
            sd[j] = d if np.isfinite(d) else DMAX_M
            dep[j] = max(0.0, -d) * 1000.0 if np.isfinite(d) else 0.0
            fis[j] = fi
        return sd, dep, fis

    def interval_samples(f_prev, f):
        """substep rule: for the frame interval (f_prev, f), every source vertex's depth (mm) and category at the
        N-1 interior sub-poses t = i/N. The poses are Blender's own evaluation at that sub-frame (keyed rotations as
        Blender interpolates them, root, shape keys), so nothing here assumes a slerp. Returns {source: (depths, cats)},
        each (N-1, m); the scene is left at frame f."""
        N = int(c["substeps"]) * max(1, int(np.ceil(abs(f - f_prev))))
        acc = {src["name"]: ([], []) for src in sources if len(src["idx"])}
        for i in range(1, N):
            g = f_prev + (f - f_prev) * i / N
            whole = int(np.floor(g))
            sc.frame_set(whole, subframe=float(g - whole))
            bpy.context.view_layer.update()
            Wt, trit = _evaluate(body)
            built_t = build(Wt, trit, _tri_normals(Wt, trit))
            for src in sources:
                if len(src["idx"]) == 0:
                    continue
                bvh, nrm, cats = built_t[src["surf"]]
                Ws = _evaluate(src["obj"])[0] if "obj" in src else Wt
                _, dep, fis = measure(src, bvh, nrm, Ws)
                acc[src["name"]][0].append(dep)
                acc[src["name"]][1].append(cats[fis])
        sc.frame_set(f)
        bpy.context.view_layer.update()
        return {k: (np.array(v[0]), np.array(v[1], dtype=object)) for k, v in acc.items() if v[0]}

    per_frame = []
    prev = {}
    captured = {}
    t0 = time.time()
    last_f = None
    for k, f in enumerate(frames):
        sc.frame_set(f)
        bpy.context.view_layer.update()
        W, tri = _evaluate(body)
        normals = _tri_normals(W, tri)
        built = build(W, tri, normals)
        interval = {}
        if c["tunnel"] == "substep" and last_f is not None:
            interval = interval_samples(last_f, f)
        row = {"frame": f}
        for src in sources:
            idx = src["idx"]
            if len(idx) == 0:
                continue
            bvh, nrm, cats = built[src["surf"]]
            Ws = _evaluate(src["obj"])[0] if "obj" in src else W
            sd, dep, fis = measure(src, bvh, nrm, Ws)
            dep_cat = cats[fis]
            if f in capture:
                captured.setdefault(f, {})[src["name"]] = (idx.copy(), dep.copy(), dep_cat.copy())
            for cat in set(dep_cat.tolist()):
                name = _pair_name(src, cat)
                if name is None:
                    continue
                sel = dep_cat == cat
                v = frame_verdict(dep[sel], c["contact_mm"], c["fail_mm"], c["min_verts"])
                v["min_gap_mm"] = float(sd[sel].min()) * 1000.0
                row[name] = v
                o = out[name]
                if v["min_gap_mm"] < o["min_gap_mm"]:
                    o["min_gap_mm"], o["min_gap_frame"] = v["min_gap_mm"], f
                jm = int(np.nonzero(sel)[0][np.argmax(dep[sel])])
                if v["max_mm"] > o["max_mm"]:
                    o["max_mm"], o["max_frame"] = v["max_mm"], f
                    o["max_bone"] = src["name"] if "obj" in src else (dom_ev[idx[jm]] or "")
                if v["fail"]:
                    o["fail_frames"].add(f)
            # pass-throughs: a vertex outside at both frame ends (the interval's in-between poses are not the ends)
            if src["name"] in prev:
                pW, psd = prev[src["name"]]
                if c["tunnel"] == "chord":
                    for j, vi in enumerate(idx):
                        if psd[j] <= 0 or sd[j] <= 0:
                            continue
                        hits = _crossing_hits(bvh, pW[j], Ws[vi])
                        if len(hits) < 2:
                            continue
                        cat = cats[hits[0][1]]
                        name = _pair_name(src, cat)
                        if name is None:
                            continue
                        ch = chord_mm([h[0] for h in hits])
                        _record_tunnel(out[name], f, ch, _vbone(src, vi, dom_ev), c)
                elif src["name"] in interval:
                    dm, cm = interval[src["name"]]
                    dmaxs, kks = interval_worst(dm)
                    for j, vi in enumerate(idx):
                        if psd[j] <= 0 or sd[j] <= 0:
                            continue
                        kk = int(kks[j])
                        dmax = float(dmaxs[j])
                        if dmax <= c["contact_mm"]:
                            continue
                        name = _pair_name(src, cm[kk, j])
                        if name is None:
                            continue
                        # the chord of the same vertex, logged beside the sub-step depth: what the first rule saw
                        hits = _crossing_hits(bvh, pW[j], Ws[vi])
                        ch = chord_mm([h[0] for h in hits]) if len(hits) >= 2 else 0.0
                        _record_tunnel(out[name], f, dmax, _vbone(src, vi, dom_ev), c, chord=ch)
            prev[src["name"]] = (Ws[idx].copy(), sd)
        per_frame.append(row)
        last_f = f
        if progress:
            progress(k + 1, len(frames))
    for name, o in out.items():
        # a pass-through fails a frame like a depth does: several vertices, not one (one vertex is noise)
        for f, n in o["tunnel_count"].items():
            if n >= c["min_verts"]:
                o["fail_frames"].add(f)
        del o["tunnel_count"]
        o["fail_frames"] = sorted(o["fail_frames"])
        failed = set(o["fail_frames"])
        o["fail_runs"] = runs([(f, f in failed) for f in frames])
    total = sum(len(o["fail_frames"]) for o in out.values())
    return dict(pairs=out, per_frame=per_frame, config=c, n_frames=len(frames), frame_range=(frames[0], frames[-1]),
                seconds=time.time() - t0, fail_frames_total=total, captured=captured)


def _vbone(src, vi, dom_ev):
    return src["name"] if "obj" in src else (dom_ev[vi] or "")


def _record_tunnel(o, f, depth, vbone, c, chord=None):
    """Book one pass-through event on its pair: the depth is the chord (chord rule) or the deepest in-between sub-pose
    (substep rule). chord is the straight chord of the same vertex, logged in the substep rule for comparison."""
    if chord is None:
        entry = dict(frame=f, chord_mm=round(depth, 2), vertex_bone=vbone)
    else:
        entry = dict(frame=f, chord_mm=round(chord, 2), depth_mm=round(depth, 2), vertex_bone=vbone, method="substep")
    o["tunnels"].append(entry)
    if depth > o["tunnel_max_mm"]:
        o["tunnel_max_mm"], o["tunnel_frame"] = depth, f
    if depth >= c["fail_mm"]:
        o["tunnel_count"][f] = o["tunnel_count"].get(f, 0) + 1


def _face_category(dom_ev, face, key):
    """Category of a triangle for a surface: the most common category of its three vertices, as seen from the
    surface's side (arm surfaces are seen from the side whose arm is removed)."""
    side = key[1] if len(key) > 1 else None
    cs = []
    for vi in face:
        b = dom_ev[vi]
        if key[0] == "all":
            cs.append(category(b, None))
        elif key[0] == "arm":
            cs.append(category(b, side))
        else:
            cs.append("legs" if leg_bone(b) else None)
    cs = [x for x in cs if x]
    return max(set(cs), key=cs.count) if cs else "none"


def _pair_name(src, cat):
    if cat == "none" or cat is None:
        return None
    if src["surf"][0] == "legs":
        return f"{src['name']} vs legs_{src['surf'][1]}" if cat == "legs" else None
    return f"{src['name']} vs {cat}"
