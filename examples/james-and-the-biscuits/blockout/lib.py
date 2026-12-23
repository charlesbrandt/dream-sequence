"""Matrices, asset building, the stage, and the two kinds of actor."""
import functools
import json
import os
import re
import shutil
import sys
from contextlib import contextmanager
import struct
import subprocess
from math import atan2, cos, pi, radians, sin, sqrt
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
BUILD = HERE / "build"
SHAPE_BUILDER = HERE / "assets/build_shapes.py"


def blender():
    """The Blender to run: $BLENDER, else `blender` on PATH."""
    name = os.environ.get("BLENDER") or "blender"
    found = shutil.which(name)
    if not found:
        raise SystemExit(f"Blender not found ({name}). Install Blender 5.3 from blender.org, "
                         "then put it on PATH or set $BLENDER.")
    return found


# ---------------------------------------------------------------- matrices
def I():
    return np.eye(4)


def T(x=0, y=0, z=0):
    m = I()
    m[:3, 3] = (x, y, z)
    return m


def S(x, y=None, z=None):
    y = x if y is None else y
    z = x if z is None else z
    return np.diag([x, y, z, 1.0])


def R(axis, deg):
    c, s = cos(radians(deg)), sin(radians(deg))
    m = I()
    i, j = {"x": (1, 2), "y": (2, 0), "z": (0, 1)}[axis]
    m[i, i] = m[j, j] = c
    m[i, j], m[j, i] = -s, s
    return m


def chain(*ms):
    out = I()
    for m in ms:
        out = out @ m
    return out


def V(*a):
    return np.array(a, dtype=float)


def along(p0, p1):
    """Frame whose +Z runs from p0 to p1, origin at p0. Returns (matrix, length)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    n = float(np.linalg.norm(d)) or 1e-6
    z = d / n
    ref = V(1, 0, 0) if abs(z[0]) < 0.9 else V(0, 1, 0)
    x = np.cross(ref, z)
    x /= np.linalg.norm(x)
    m = I()
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, np.cross(z, x), z, p0
    return m, n


def ease(t, a=0.0, b=1.0):
    u = min(max((t - a) / (b - a), 0.0), 1.0)
    return u * u * (3 - 2 * u)


# ---------------------------------------------------------------- assets
def _glb_parts(path):
    data = path.read_bytes()
    jlen = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + jlen])
    blob = data[20 + jlen + 8:]
    ctype = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
    width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def acc(i):
        a = doc["accessors"][i]
        view = doc["bufferViews"][a["bufferView"]]
        dt, w = ctype[a["componentType"]], width[a["type"]]
        off = view.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = view.get("byteStride", 0)
        size = np.dtype(dt).itemsize * w
        if stride and stride != size:
            raw = b"".join(blob[off + k * stride: off + k * stride + size] for k in range(a["count"]))
            return np.frombuffer(raw, dt).reshape(a["count"], w)
        return np.frombuffer(blob, dt, a["count"] * w, off).reshape(a["count"], w)

    def yup_to_zup(a):
        return np.stack([a[:, 0], -a[:, 2], a[:, 1]], axis=1).astype(np.float32)

    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        if any(k in node for k in ("translation", "rotation", "scale", "matrix")):
            raise SystemExit(f"{path.name}: node {node['name']} has a transform; not handled")
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            pos = yup_to_zup(acc(prim["attributes"]["POSITION"]))
            nrm = yup_to_zup(acc(prim["attributes"]["NORMAL"]))
            idx = acc(prim["indices"]).astype(np.uint32).reshape(-1, 3)
            colour, pattern = (0.8, 0.8, 0.8), 0
            if "material" in prim:
                mat = doc["materials"][prim["material"]]
                lin = mat.get("pbrMetallicRoughness", {}).get("baseColorFactor", [0.8] * 3)[:3]
                colour = tuple(c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in lin)
                found = re.match(r"p(\d+)", mat.get("name", ""))  # "p3", or "p3__2" from Blender
                if found:
                    pattern = int(found.group(1))
            yield node["name"], pos, nrm, idx, colour, pattern


class Assets:
    def __init__(self, build=True):
        """build=False reuses the GLB files already written."""
        BUILD.mkdir(exist_ok=True)
        self.meshes, self.parts = [], {}
        self.proxy = {}  # drawn mesh -> the mesh the overlap check uses instead, or None
        sources = sorted((HERE / "assets").glob("*.shapes"))
        stale = [src for src in sources
                 if build or not (BUILD / f"{src.stem}.glb").exists()
                 or (BUILD / f"{src.stem}.glb").stat().st_mtime < max(src.stat().st_mtime, SHAPE_BUILDER.stat().st_mtime)]
        if stale:
            run = subprocess.run([blender(), "--background", "--factory-startup", "--python-exit-code", "1",
                                  "--python", str(SHAPE_BUILDER), "--", str(BUILD), *map(str, stale)],
                                 capture_output=True, text=True)
            if run.returncode:
                raise SystemExit(f"building shapes failed\n{run.stdout[-2000:]}\n{run.stderr[-2000:]}")
        for src in sources:
            glb = BUILD / f"{src.stem}.glb"
            for name, pos, nrm, idx, colour, pattern in _glb_parts(glb):
                if name in self.parts:
                    raise SystemExit(f"duplicate part name {name}")
                self.parts[name] = (len(self.meshes), colour, pattern)
                self.meshes.append((pos, nrm, idx))

    def write(self, path):
        with open(path, "wb") as f:
            f.write(struct.pack("<I", len(self.meshes)))
            for pos, nrm, idx in self.meshes:
                f.write(struct.pack("<II", len(pos), len(idx)))
                f.write(pos.astype("<f4").tobytes())
                f.write(nrm.astype("<f4").tobytes())
                f.write(idx.astype("<u4").tobytes())


# ---------------------------------------------------------------- stage
EMISSIVE, NOSHADOW, NOLINE = 1, 2, 4


def _caller():
    """An unnamed part is its own thing, named after the line that placed it."""
    f = sys._getframe(2)
    while f and os.path.basename(f.f_code.co_filename) == "lib.py":
        f = f.f_back
    return f"{f.f_code.co_name}:{f.f_lineno}" if f else "?"


def thing(name):
    """Decorator: the parts a set piece or actor puts down are one thing."""
    def wrap(fn):
        @functools.wraps(fn)
        def inner(st, *args, **kw):
            label = name(*args) if callable(name) else name
            with st.entity(label):
                return fn(st, *args, **kw)
        return inner
    return wrap


class Stage:
    """One frame being assembled."""

    def __init__(self, assets):
        self.a = assets
        self.lines = []
        self.placed = []  # (thing, mesh id, matrix, line number): the solids, for collide.py
        self.dented = []
        self._thing = None
        self._group = 0

    @contextmanager
    def entity(self, name):
        """Everything put inside is one thing. The outermost name wins."""
        outer = self._thing
        self._thing = outer or name
        try:
            yield
        finally:
            self._thing = outer

    def solids(self):
        """The placed list as the overlap check should see it."""
        return [(name, self.a.proxy.get(mesh, mesh), m, line) for name, mesh, m, line in self.placed
                if self.a.proxy.get(mesh, mesh) is not None]

    def group(self):
        self._group += 1
        return self._group

    def put(self, part, m=None, color=None, group=None, pattern=None, alpha=1.0, flags=0):
        mesh, base, pat = self.a.parts[part]
        m = I() if m is None else m
        c = base if color is None else color
        g = self.group() if group is None else group
        m4 = m
        if alpha >= 1.0 and not (flags & EMISSIVE and flags & NOLINE):  # motes and steam are not solid
            self.placed.append((self._thing or _caller(), mesh, m4, len(self.lines)))
        vals = " ".join(f"{v:.5f}" for v in m[:3].ravel())
        self.lines.append(f"i {mesh} {g} {pat if pattern is None else pattern} "
                          f"{c[0]:.3f} {c[1]:.3f} {c[2]:.3f} {alpha} {flags} {vals}")

    def box(self, centre, size, color, m=None, part="block", **kw):
        m = I() if m is None else m
        self.put(part, m @ T(*centre) @ S(*size), color, **kw)

    def ball(self, centre, radii, color, m=None, **kw):
        m = I() if m is None else m
        radii = (radii,) * 3 if np.isscalar(radii) else radii
        self.put("ball", m @ T(*centre) @ S(*radii), color, **kw)

    def stick(self, p0, p1, radius, color, m=None, part="rod", **kw):
        f, n = along(p0, p1)
        m = I() if m is None else m
        self.put(part, m @ f @ S(radius, radius, n), color, **kw)

    def curve(self, pts, radius, color, m=None, **kw):
        g = kw.pop("group", None) or self.group()
        for p0, p1 in zip(pts, pts[1:]):
            self.stick(p0, p1, radius, color, m, group=g, **kw)


# ---------------------------------------------------------------- the cat
ORANGE, DARK, CREAM = (0.95, 0.64, 0.24), (0.74, 0.36, 0.09), (0.98, 0.93, 0.82)
INK, PINK = (0.16, 0.09, 0.07), (0.90, 0.56, 0.52)


def cat_head(st, m, eyes=1.0, look=0.0, ear_twitch=0.0):
    """Head centred on m, facing +X. eyes: 0 closed .. 1 open. look: pupils sideways."""
    g = st.group()
    st.ball((0, 0, 0), (0.072, 0.082, 0.070), ORANGE, m, group=g, pattern=2)
    for s in (-1, 1):
        st.ball((0.052, s * 0.019, -0.027), (0.028, 0.027, 0.022), CREAM, m, group=g, flags=NOLINE)
        ear = m @ T(-0.004, s * 0.046, 0.045) @ R("x", -s * (24 + (ear_twitch if s > 0 else 0)))
        st.put("cone4", ear @ S(0.024, 0.036, 0.068), ORANGE, group=g + 500)
        st.put("cone4", ear @ T(0.011, 0, 0.006) @ S(0.015, 0.022, 0.048), PINK, group=g, flags=NOLINE)
        eye = V(0.064, s * 0.031, 0.008)
        if eyes > 0.15:
            st.ball(eye, (0.010, 0.017, 0.014 * eyes), (0.78, 0.68, 0.20), m, group=st.group())
            st.ball(eye + V(0.0085, look * 0.008, 0), (0.004, 0.0048, 0.011 * eyes), INK, m, group=g, flags=NOLINE)
        else:  # a contented upturned arc
            st.curve([eye + V(0.008 - abs(k) * 0.001, k * 0.006, 0.004 * (1 - (k / 2) ** 2) - 0.002)
                      for k in range(-2, 3)], 0.0026, INK, m, flags=NOLINE)
        for k, dz in enumerate((0.004, -0.008, -0.019)):
            st.curve([(0.070, s * 0.030, dz - 0.024), (0.070, s * 0.072, dz - 0.020),
                      (0.052, s * 0.118, dz * 1.8 - 0.024)], 0.0009, (0.86, 0.82, 0.74), m, flags=NOLINE | NOSHADOW)
    st.ball((0.079, 0, -0.013), (0.008, 0.012, 0.007), PINK, m, group=g, flags=NOLINE)
    st.curve([(0.080, 0, -0.022), (0.078, 0, -0.033), (0.072, -0.014, -0.038)], 0.0016, INK, m, flags=NOLINE)
    st.curve([(0.078, 0, -0.033), (0.072, 0.014, -0.038)], 0.0016, INK, m, flags=NOLINE)


def cat_tail(st, pts, m, r=0.026):
    """A striped tail through control points (Catmull-Rom)."""
    p = [np.array(q, float) for q in pts]
    p = [2 * p[0] - p[1]] + p + [2 * p[-1] - p[-2]]
    path = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        for k in range(8):
            u = k / 8
            path.append(0.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u ** 2 + (3 * b - a - 3 * c + d) * u ** 3))
    path.append(p[-2])
    g = st.group()
    n = len(path) - 1
    for k, (a, b) in enumerate(zip(path, path[1:])):
        rr = r * (1.0 - 0.18 * k / n)
        col = DARK if (k // 2) % 3 == 2 or k > n - 3 else ORANGE
        st.stick(a, b, rr, col, m, group=g)
        st.ball(b, rr * 1.0, col, m, group=g)


def cat_leg(st, m, hip, paw, r=0.028, colour=ORANGE):
    g = st.group()
    hip, paw = V(*hip), V(*paw)
    knee = (hip + paw) / 2 + V(-0.008, 0, 0)
    st.stick(hip, knee, r * 1.12, colour, m, part="limb", group=g)
    st.ball(knee, r * 0.88, colour, m, group=g)
    st.stick(knee, paw + V(0, 0, 0.012), r * 0.86, colour, m, group=g)
    for k in (0.35, 0.65):
        a = knee + (paw - knee) * k
        st.stick(a, a + (paw - knee) * 0.09, r * 0.90, DARK, m, group=g, flags=NOLINE)
    st.ball(paw + V(0.010, 0, 0.018), (0.036, 0.030, 0.021), CREAM, m, group=g)
    for s in (-1, 1):
        st.curve([paw + V(0.045, s * 0.010, 0.022), paw + V(0.040, s * 0.010, 0.006)], 0.0012, INK, m, flags=NOLINE)


@thing("james")
def cat_standing(st, m, paws=None, head=None, eyes=1.0, tail=0.0, look=0.0, crouch=0.0):
    """Faces +X, paws on z=0. paws: lift and stride per paw {FL,FR,BL,BR: (dx, dz)}."""
    paws = paws or {}
    low = T(0, 0, -crouch)
    st.put("stand", m @ low @ T(0, 0, 0.215))
    for key, hx, s in (("FL", 0.11, 1), ("FR", 0.11, -1), ("BL", -0.125, 1), ("BR", -0.125, -1)):
        dx, dz = paws.get(key, (0, 0))
        if key[0] == "B":
            st.ball((hx, s * 0.050, 0.185), (0.066, 0.040, 0.076), ORANGE, m @ low, pattern=0)
        cat_leg(st, m, (hx, s * 0.045, 0.185 - crouch), (hx + dx, s * 0.052, dz))
    h = T(0.205, 0, 0.315) if head is None else head
    cat_head(st, m @ low @ h, eyes=eyes, look=look)
    cat_tail(st, [(-0.175, 0, 0.245), (-0.27, 0, 0.29), (-0.34, 0.02 * tail, 0.35),
                  (-0.37, 0.07 * tail, 0.43)], m @ low)


SIT_BODY = []  # the skinned sitting body's parts, one per coat colour; set by shots.prepare


@thing("james")
def cat_sitting(st, m, head_yaw=0.0, head_pitch=0.0, eyes=1.0, look=0.0, sway=0.0, tail_side=1, wrap=True, wag=0.0):
    """Sitting upright, faces +X, rump on z=0. The body is blender/sit.py's skin.
    wrap=False hangs the tail over a ledge; wag is then its swish, in cycles."""
    g = st.group()
    for name in SIT_BODY:
        st.put(name, m, group=g)
    cat_head(st, m @ T(0.075, 0, 0.335) @ R("z", head_yaw) @ R("y", head_pitch), eyes=eyes, look=look)
    s = tail_side
    if wrap:
        cat_tail(st, [(-0.13, 0, 0.05), (-0.13, s * 0.11, 0.028), (-0.01, s * 0.155, 0.026),
                      (0.11, s * 0.115, 0.026), (0.155, s * (0.02 + 0.05 * sway), 0.028 + 0.02 * abs(sway))], m)
    else:  # hanging over a ledge: a contented wag that rolls down to a curled-up tip
        def swish(lag, reach):
            return reach * sin(2 * pi * (wag - lag))

        # straight back past the front edge of the ledge first, then down
        cat_tail(st, [(-0.12, 0, 0.05), (-0.19, 0, 0.036), (-0.255, 0, 0.026), (-0.295, 0, -0.07),
                      (-0.30, swish(0.0, 0.03), -0.125), (-0.305, swish(0.10, 0.07), -0.155),
                      (-0.315, swish(0.20, 0.11), -0.115 + abs(swish(0.20, 0.02)))], m)


CURL_BODY = []  # the same for the sleeping one


@thing("james")
def cat_curled(st, m, breath=0.0):
    """Asleep in a ring, facing the camera when m has no yaw (camera at -Y). The body is
    blender/curl.py's skin."""
    k = 1.0 + 0.035 * breath
    g = st.group()
    for name in CURL_BODY:
        st.put(name, m @ S(1, k, k), group=g)
    cat_head(st, m @ T(0.105, -0.095, 0.085 + 0.004 * breath) @ R("z", -128) @ R("y", 18) @ R("x", -14), eyes=0.0)
    cat_tail(st, [(-0.15, 0.03, 0.05), (-0.17, -0.09, 0.035), (-0.08, -0.155, 0.032),
                  (0.03, -0.165, 0.038), (0.075, -0.158, 0.058)], m)


# ---------------------------------------------------------------- people
PEOPLE = {
    "amara": dict(h=1.74, w=1.00, skin=(0.46, 0.29, 0.20), top=(0.97, 0.80, 0.22), coat=(0.14, 0.45, 0.47),
                  legs=(0.24, 0.27, 0.36), hair=(0.11, 0.08, 0.07), style="puff"),
    "mei": dict(h=1.60, w=0.88, skin=(0.95, 0.78, 0.62), top=(0.95, 0.91, 0.80), coat=(0.48, 0.24, 0.40),
                legs=(0.30, 0.40, 0.56), hair=(0.09, 0.07, 0.08), style="pony"),
    "dev": dict(h=1.78, w=1.10, skin=(0.66, 0.45, 0.31), top=(0.52, 0.15, 0.20), coat=(0.17, 0.23, 0.40),
                legs=(0.27, 0.25, 0.26), hair=(0.10, 0.07, 0.06), style="short", beard=(0.11, 0.08, 0.07), glasses=True),
    "theo": dict(h=1.72, w=1.28, skin=(0.96, 0.76, 0.66), top=(0.60, 0.27, 0.22), coat=(0.36, 0.45, 0.26),
                 legs=(0.40, 0.34, 0.26), hair=(0.90, 0.89, 0.86), style="thin", beard=(0.93, 0.92, 0.89)),
    "delgado": dict(h=1.62, w=1.08, skin=(0.76, 0.54, 0.38), top=(0.82, 0.62, 0.14), coat=(0.82, 0.62, 0.14),
                    legs=(0.32, 0.38, 0.46), hair=(0.35, 0.31, 0.30), style="bun"),
}


def _ik(a, b, l1, l2, hint):
    """Middle joint of a two-bone limb from a to b, bending toward hint."""
    d = b - a
    n = float(np.linalg.norm(d))
    reach = (l1 + l2) * 0.999
    if n > reach:
        b = a + d * reach / n
        d, n = b - a, reach
    u = d / max(n, 1e-6)
    x = (l1 * l1 - l2 * l2 + n * n) / (2 * max(n, 1e-6))
    y = sqrt(max(l1 * l1 - x * x, 0.0))
    side = hint - u * float(hint @ u)
    side /= np.linalg.norm(side) or 1.0
    return a + u * x + side * y, b


@thing(lambda who, m, *a: f"{who} in the street" if m[1, 3] > 6 else who)
def person(st, who, m, hands=None, sit=None, lean=0.0, head_yaw=0.0, head_pitch=0.0,
           smile=1.0, eyes=1.0, coat=False, apron=None, shake=0.0, mouth_open=0.0, mitts=None):
    """Faces +X, feet at z=0. hands: (left, right) targets in body space, in metres for a
    1.7 m figure. sit: seat height. lean: degrees forward from the hips."""
    p = PEOPLE[who]
    k, w = p["h"] / 1.70, p["w"]
    m = m @ S(k)
    skin, top = p["skin"], p["coat"] if coat else p["top"]
    hip_z = 0.92 if sit is None else sit / k + 0.09
    upper = m @ T(0, 0, hip_z + shake) @ R("y", lean)

    torso = st.group()
    st.ball((0, 0, 0.34), (0.135 * w, 0.195 * w, 0.27), top, upper, group=torso)
    st.ball((0, 0, 0.46), (0.130 * w, 0.215 * w, 0.14), top, upper, group=torso)
    st.ball((0, 0, 0.08), (0.135 * w, 0.170 * w, 0.17), top if coat else p["legs"], upper, group=torso)
    if coat:
        st.stick((0, 0, -0.22), (0, 0, 0.30), 0.175 * w, top, upper, group=torso)
        for z in (0.12, 0.28, 0.44):
            st.ball((0.170 * w, 0, z), 0.016, (0.12, 0.11, 0.10), upper, group=torso, flags=NOLINE)
    if apron:
        st.box((0.142 * w, 0, 0.14), (0.02, 0.24 * w, 0.50), apron, upper, group=st.group())
    if who == "amara":
        st.put("ring", upper @ T(0.01, 0, 0.555) @ S(0.085, 0.085, 0.45), (0.97, 0.80, 0.22))

    for s in (1, -1):  # legs
        hip = V(0, s * 0.085 * w, hip_z + shake * 0.3)
        foot = V(0.02 if sit is None else 0.46, s * 0.11 * w, 0.06)
        knee, foot = _ik(hip, foot, 0.45, 0.45, V(1, 0, 0.6))
        g = st.group()
        st.stick(hip, knee, 0.085 * w, p["legs"], m, part="limb", group=g)
        st.ball(knee, 0.066 * w, p["legs"], m, group=g)
        st.stick(knee, foot, 0.065 * w, p["legs"], m, part="limb", group=g)
        st.ball(foot + V(0.05, 0, -0.015), (0.115, 0.058, 0.048), (0.22, 0.15, 0.12), m)

    hands = hands or ((0.06, 0.29, 0.02), (0.06, -0.29, 0.02))
    held = []
    for i, s in enumerate((1, -1)):  # arms, in the torso's frame
        sh = V(0, s * 0.215 * w, 0.49)
        target = V(*hands[i])
        # a hand raised to the face keeps its elbow down
        hint = V(0.3, s * 0.3, -1.0) if target[2] > 0.4 and target[0] < 0.28 else V(-0.4, s * 0.9, -0.5)
        elbow, hand = _ik(sh, target, 0.29, 0.27, hint)
        g = st.group()
        st.ball(sh, 0.060 * w, top, upper, group=g)
        st.stick(sh, elbow, 0.056 * w, top, upper, part="limb", group=g)
        st.ball(elbow, 0.048 * w, top, upper, group=g)
        st.stick(elbow, hand, 0.048 * w, top, upper, part="limb", group=g)
        cuff = hand + (elbow - hand) * 0.17
        st.stick(cuff, cuff + (elbow - hand) * 0.08, 0.050 * w, tuple(c * 0.82 for c in top), upper, group=g)
        aim = (hand - elbow) / (np.linalg.norm(hand - elbow) or 1)
        f, _ = along(hand, hand + aim)
        st.put("ball", upper @ f @ T(0, 0, 0.035) @ S(0.040, 0.030, 0.052), skin)
        held.append(upper @ T(*hand))

    head = upper @ T(0, 0, 0.74) @ R("z", head_yaw) @ R("y", head_pitch)
    st.stick((0, 0, 0.55), (0, 0, 0.68), 0.052, skin, upper)
    g = st.group()
    st.ball((0, 0, 0), (0.112, 0.108, 0.132), skin, head, group=g)
    for s in (-1, 1):
        st.ball((-0.005, s * 0.108, 0), (0.022, 0.016, 0.032), skin, head, group=g)
        if eyes > 0.4:
            st.ball((0.104, s * 0.038, 0.016), (0.008, 0.012, 0.015 * eyes), INK, head, flags=NOLINE)
        else:
            st.curve([(0.108, s * 0.038 + d, 0.020 - abs(d) * 0.35) for d in (-0.020, 0, 0.020)],
                     0.0032, INK, head, flags=NOLINE)
        st.curve([(0.102, s * 0.020, 0.052), (0.105, s * 0.040, 0.060), (0.096, s * 0.060, 0.052)],
                 0.0042, tuple(c * 0.9 for c in p["hair"]), head, flags=NOLINE)
        st.ball((0.092, s * 0.062, -0.024), (0.012, 0.022, 0.014), (min(skin[0] * 1.05, 1), skin[1] * 0.74, skin[2] * 0.76),
                head, group=g, flags=NOLINE)
    st.ball((0.112, 0, -0.012), (0.018, 0.018, 0.022), tuple(c * 0.95 for c in skin), head, group=g)
    my = -0.052
    if mouth_open > 0.2:
        st.ball((0.104, 0, my), (0.010, 0.028, 0.018 * mouth_open), (0.45, 0.14, 0.12), head, flags=NOLINE)
    else:
        lift = 0.016 * smile
        st.curve([(0.111 - abs(u) * 0.008, u * 0.018, my - lift * (1 - (u / 2) ** 2) + lift * 0.4) for u in range(-2, 3)],
                 0.0040, (0.42, 0.12, 0.10), head, flags=NOLINE)

    hair, style, hg = p["hair"], p["style"], st.group()
    if style == "puff":
        st.ball((-0.030, 0, 0.040), (0.118, 0.118, 0.112), hair, head, group=hg)
        st.ball((-0.035, 0, 0.195), (0.115, 0.125, 0.105), hair, head, group=hg)
    elif style == "pony":
        st.ball((-0.022, 0, 0.032), (0.122, 0.122, 0.128), hair, head, group=hg)
        for i in range(4):
            st.ball((0.085 - 0.006 * abs(i - 1.5), -0.063 + i * 0.042, 0.095), (0.030, 0.028, 0.034), hair, head, group=hg)
        st.ball((-0.17, 0, -0.02), (0.058, 0.055, 0.125), hair, head)
    elif style == "short":
        st.ball((-0.018, 0, 0.040), (0.118, 0.116, 0.118), hair, head, group=hg)
        for i in range(5):
            st.ball((0.062, -0.064 + i * 0.032, 0.108 + 0.008 * (i % 2)), (0.040, 0.026, 0.030), hair, head, group=hg)
    elif style == "thin":
        st.ball((-0.028, 0, 0.012), (0.110, 0.118, 0.105), hair, head, group=hg)
    elif style == "bun":
        st.ball((-0.022, 0, 0.034), (0.122, 0.120, 0.124), hair, head, group=hg)
        st.ball((-0.115, 0, 0.105), 0.062, hair, head)
    if "beard" in p:
        b = st.group()
        long = 1.5 if who == "theo" else 1.0
        st.ball((0.050, 0, -0.080 - 0.012 * long), (0.070, 0.082, 0.048 * long), p["beard"], head, group=b)
        for s in (-1, 1):
            st.ball((0.108, s * 0.022, -0.036), (0.014, 0.028, 0.011), p["beard"], head, group=b)
            st.ball((0.035, s * 0.085, -0.055), (0.045, 0.030, 0.055), p["beard"], head, group=b)
        if mouth_open <= 0.2:
            st.curve([(0.122, u * 0.014, -0.052 - 0.006 * smile * (1 - (u / 2) ** 2)) for u in range(-2, 3)],
                     0.0040, (0.45, 0.14, 0.12), head, flags=NOLINE)
    if p.get("glasses"):
        for s in (-1, 1):
            st.put("ring", head @ T(0.124, s * 0.040, 0.014) @ R("y", 90) @ S(0.030, 0.030, 0.035), INK, flags=NOLINE)
        st.curve([(0.126, -0.012, 0.020), (0.126, 0.012, 0.020)], 0.003, INK, head, flags=NOLINE)
    return held, upper
