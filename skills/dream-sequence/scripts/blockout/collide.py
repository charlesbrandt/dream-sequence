"""Overlap check: which solid things pass through each other, frame by frame.

Parts are grouped into *things* (a person with what they hold, the cat, a
bookcase, the room). Two parts of different things collide when points on one's
surface lie inside the other's mesh by more than the tolerance. Tested on the
real meshes, so walking through the arch in a door is not a collision.

Example to adapt. Needs only numpy; meshes must be watertight.

    check = Checker(meshes)             # {mesh id: (vertices Nx3, anything, triangles Mx3)}
    hits = check.frame(placed)          # [(thing name, mesh id, 4x4 placement, instance no.)]
    rows = summarise([(frame_no, hits)])

Tolerances are in metres and were set for people and furniture in a flat.
"""
import numpy as np

TOL = 0.012       # metres of penetration that counts
SPACING = 0.012   # surface sample spacing
SKIP_THIN = 0.004  # whiskers, painted stripes, creases
BATCH = 2_000_000   # point-triangle tests held in memory at once
RAY = np.array([0.5345, 0.2673, 0.8018])  # tilted, so it rarely grazes an edge
ACROSS = np.linalg.svd(RAY[None])[2][1:]  # two directions square to the ray


def _halton(n, base):
    out, f, i = np.zeros(len(n)), 1.0, n.copy()
    while i.any():
        f /= base
        out += f * (i % base)
        i //= base
    return out


def _distance(p, tri, margin=0.025):
    """Exact distance from each point to the nearest triangle."""
    near = ((tri.max(1) > p.min(0) - margin) & (tri.min(1) < p.max(0) + margin)).all(1)
    if not near.all():
        # Only the triangles near these points. A distance found within the margin
        # is the true one; otherwise search again, wider.
        out = _distance(p, tri[near], margin=np.inf) if near.any() else None
        if out is not None and out.max() <= margin:
            return out
        return _distance(p, tri, margin=margin * 4 if margin < 1 else np.inf)
    a, e1, e2 = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    d00, d01, d11 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-18)
    edges = [(a, e1), (a, e2), (a + e1, e2 - e1)]
    out = []
    step = max(200000 // len(tri), 1)
    for i in range(0, len(p), step):
        v = p[i:i + step, None] - a[None]
        d20, d21 = (v * e1).sum(2), (v * e2).sum(2)
        s, t = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
        face = ((v - s[..., None] * e1 - t[..., None] * e2) ** 2).sum(2)
        best = np.where((s >= 0) & (t >= 0) & (s + t <= 1), face, np.inf)
        for start, edge in edges:
            w = p[i:i + step, None] - start[None]
            u = np.clip((w * edge).sum(2) / np.maximum((edge * edge).sum(1), 1e-18), 0, 1)
            best = np.minimum(best, ((w - u[..., None] * edge) ** 2).sum(2))
        out.append(np.sqrt(best.min(1)))
    return np.concatenate(out)


class Solid:
    """One placed mesh, in world space. Built lazily and cached by placement."""

    def __init__(self, mesh, m):
        pos, _, idx = mesh
        w = pos @ m[:3, :3].T + m[:3, 3]
        self.tri = w[idx]
        self.lo, self.hi = w.min(0), w.max(0)
        size = (pos.max(0) - pos.min(0)) * np.linalg.norm(m[:3, :3], axis=0)
        self.thin = float(size.min())
        self.verts = w
        self._pts = self._planes = self._grid = None
        self._convex = None

    def points(self):
        if self._pts is None:
            a, b, c = self.tri[:, 0], self.tri[:, 1], self.tri[:, 2]
            area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
            n = np.ceil(area / SPACING ** 2).astype(int)
            which = np.repeat(np.arange(len(n)), n)
            k = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + 1
            r1, r2 = np.sqrt(_halton(k, 2)), _halton(k, 3)
            p = (1 - r1)[:, None] * a[which] + (r1 * (1 - r2))[:, None] * b[which] + (r1 * r2)[:, None] * c[which]
            self._pts = np.concatenate([self.verts, p])
        return self._pts

    def planes(self):
        """(normals, offsets) if the mesh is convex, else None."""
        if self._convex is None:
            a = self.tri[:, 0]
            n = np.cross(self.tri[:, 1] - a, self.tri[:, 2] - a)
            length = np.linalg.norm(n, axis=1)
            keep = length > 1e-10
            n, a = n[keep] / length[keep, None], a[keep]
            d = (n * a).sum(1)
            if np.median(n @ self.verts.mean(0) - d) > 0:  # mirrored placement
                n, d = -n, -d
            step = max(BATCH // max(len(n), 1), 1)
            self._convex = all((self.verts[i:i + step] @ n.T - d).max() < 1e-4  # stops at the first dent
                               for i in range(0, len(self.verts), step))
            self._planes = (n, d)
        return self._planes if self._convex else None

    def depth_of(self, p):
        """(deepest penetration of the points p into this solid, where)."""
        p = p[((p > self.lo) & (p < self.hi)).all(1)]
        if not len(p):
            return 0.0, None
        planes = self.planes()
        if planes:
            n, d = planes
            depth = np.concatenate([(d - p[i:i + 2000] @ n.T).min(1) for i in range(0, len(p), 2000)])
        else:
            p = p[self._inside(p)]
            if not len(p):
                return 0.0, None
            p = p[::max(len(p) // 600, 1)]
            depth = _distance(p, self.tri)
        i = int(depth.argmax())
        return (float(depth[i]), p[i]) if depth[i] > 0 else (0.0, None)

    def _buckets(self):
        """Triangles by the grid cell they cover, seen along the ray. A ray from a
        point can only hit a triangle listed in the point's cell."""
        if self._grid is None:
            a = self.tri[:, 0]
            e1, e2 = self.tri[:, 1] - a, self.tri[:, 2] - a
            h = np.cross(RAY, e2)
            det = (e1 * h).sum(1)
            ok = np.abs(det) > 1e-12
            flat = self.tri[ok] @ ACROSS.T
            lo, hi = flat.min(1), flat.max(1)
            origin = lo.min(0)
            size = max(float(np.median((hi - lo).max(1))), float((hi.max(0) - origin).max()) / 256, 1e-4)
            first = np.floor((lo - origin) / size).astype(int)
            span = np.floor((hi - origin) / size).astype(int) - first + 1
            count = span[:, 0] * span[:, 1]
            which = np.repeat(np.arange(len(count)), count)
            k = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
            wide = span[which, 0]
            shape = (first + span).max(0)
            cell = (first[which, 0] + k % wide) * shape[1] + first[which, 1] + k // wide
            order = np.argsort(cell, kind="stable")
            start = np.searchsorted(cell[order], np.arange(shape[0] * shape[1] + 1))
            self._grid = (a[ok], e1[ok], e2[ok], h[ok], det[ok], origin, size, shape, start, which[order])
        return self._grid

    def _inside(self, p):
        """Ray parity, so the mesh has to be watertight."""
        a, e1, e2, h, det, origin, size, shape, start, tris = self._buckets()
        at = np.floor((p @ ACROSS.T - origin) / size).astype(int)
        on = ((at >= 0) & (at < shape)).all(1)
        cell = np.where(on, at[:, 0] * shape[1] + at[:, 1], 0)
        count = np.where(on, start[cell + 1] - start[cell], 0)
        out, total = np.zeros(len(p), bool), np.cumsum(count)
        i = 0
        while i < len(p):  # as many points as fit in one batch of tests
            done = total[i - 1] if i else 0
            j = max(int(np.searchsorted(total, done + BATCH // 4, "right")), i + 1)
            n = count[i:j]
            point = np.repeat(np.arange(i, j), n)
            k = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
            f = tris[start[cell[point]] + k]
            s = p[point] - a[f]
            u = (s * h[f]).sum(1) / det[f]
            q = np.cross(s, e1[f])
            v = q @ RAY / det[f]
            t = (q * e2[f]).sum(1) / det[f]
            hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)
            out[i:j] = np.bincount(point[hit] - i, minlength=j - i) % 2 == 1
            i = j
        return out


class Checker:
    def __init__(self, meshes, allowed=()):
        """allowed: (thing, thing, max depth) contacts that are meant to happen.
        A name ending in * matches any thing that starts with the rest."""
        self.meshes, self.allowed = meshes, allowed
        self.solids, self.pairs = {}, {}

    def _solid(self, key, m):
        if key not in self.solids:
            self.solids[key] = Solid(self.meshes[key[0]], m)
        return self.solids[key]

    def _limit(self, a, b):
        def match(pattern, name):
            return name.startswith(pattern[:-1]) if pattern.endswith("*") else name == pattern
        return max((d for x, y, d in self.allowed
                    if (match(x, a) and match(y, b)) or (match(x, b) and match(y, a))), default=0.0)

    def frame(self, placed):
        """placed: (thing, mesh id, 4x4, instance number). Returns the hits."""
        keys = [(mid, m.astype(np.float32).tobytes()) for _, mid, m, _ in placed]
        solids = [self._solid(k, p[2]) for k, p in zip(keys, placed)]
        lo, hi = np.array([s.lo for s in solids]), np.array([s.hi for s in solids])
        names = {n: i for i, n in enumerate(sorted({p[0] for p in placed}))}
        thing = np.array([names[p[0]] for p in placed])
        live = np.array([s.thin >= SKIP_THIN for s in solids])
        hits = []
        for i in np.flatnonzero(live):
            near = ((lo[i] < hi - 0.003) & (hi[i] > lo + 0.003)).all(1) & live & (thing != thing[i])
            near[:i + 1] = False
            for j in np.flatnonzero(near):
                key = (keys[i], keys[j])
                if key not in self.pairs:
                    a, b = solids[i], solids[j]
                    d1, p1 = b.depth_of(a.points())
                    d2, p2 = a.depth_of(b.points())
                    self.pairs[key] = (d1, p1) if d1 >= d2 else (d2, p2)
                depth, at = self.pairs[key]
                tol = min(TOL, 0.4 * min(solids[i].thin, solids[j].thin))
                if depth > max(tol, self._limit(placed[i][0], placed[j][0])):
                    hits.append((placed[i][0], placed[j][0], depth, at, placed[i][3], placed[j][3]))
        return hits

    def trim(self, limit=6000):
        """Forget moving placements so memory stays bounded."""
        if len(self.solids) > limit:
            self.solids.clear()


def summarise(per_frame):
    """[(frame, hits)] -> one row per pair of things, deepest first."""
    rows = {}
    for n, hits in per_frame:
        for a, b, depth, at, *_ in hits:
            a, b = sorted((a, b))
            r = rows.setdefault((a, b), {"a": a, "b": b, "frames": set(), "depth": 0.0})
            r["frames"].add(n)
            if depth > r["depth"]:
                r.update(depth=depth, at=[round(float(v), 2) for v in at], worst=n)
    return sorted(rows.values(), key=lambda r: -r["depth"])
