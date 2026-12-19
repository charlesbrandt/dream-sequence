"""The set of James and the Biscuits: the whole flat, laid out by flat.py, and its set pieces.

the_flat() builds everything that is always there; shots.py places actors and cameras in it.
"""
import os
import random
from math import pi, sin

import flat as F
from lib import *

GAP = 2.05 / 4  # the missing bottom of an inside door, a quarter of its height (it was a third, 0.68 m)

# Every inside door of the flat has its bottom quarter missing; the front door is whole. JAMES_DOOR=arch: the earlier cat arch.
DOOR = os.environ.get("JAMES_DOOR", "open")
if DOOR not in ("arch", "open"):
    raise SystemExit(f"JAMES_DOOR must be arch or open, not {DOOR!r}")

BOOKS = [(0.55, 0.22, 0.18), (0.20, 0.34, 0.42), (0.44, 0.52, 0.34), (0.78, 0.60, 0.30),
         (0.48, 0.30, 0.22), (0.86, 0.80, 0.66), (0.34, 0.24, 0.36), (0.66, 0.36, 0.24)]
WALL, WOOD, WOOD_D = (0.90, 0.84, 0.72), (0.55, 0.36, 0.23), (0.40, 0.26, 0.18)
FLOUR, WHITE = (0.99, 0.97, 0.92), (0.96, 0.95, 0.92)
FACE = R("z", -90)  # turn a character toward the camera
H = 2.8
KITCHEN_WALL = (0.95, 0.84, 0.62)
CUSHION = (0.50, 0.62, 0.46)
STAIR_WALL = (0.48, 0.46, 0.64)
STEP_RISE, STEP_RUN, STEPS = 0.17, 0.27, 9
STAIR_FOOT = (F.LANDING[1] - STEPS * STEP_RUN, -STEPS * STEP_RISE)  # y, z


def cam(eye, target, fov, night=False, lamps=(), sun_dir=(-0.35, -0.55, 0.75), radius=3.0):
    base = dict(eye=eye, target=target, fov=fov, sun_dir=sun_dir, shadow=(0, 0.6, 0.6, radius), lamps=lamps)
    if night:
        return dict(base, sun=(0.10, 0.11, 0.18), amb=(0.50, 0.50, 0.66))
    return dict(base, sun=(0.36, 0.33, 0.27), amb=(0.74, 0.73, 0.74))


def wave(t, hz, phase=0.0):
    return sin(2 * pi * (hz * t + phase))


@thing("room")
def floor(st, x0=-4, x1=4, y0=-4, y1=4, z=0.0):
    st.box(((x0 + x1) / 2, (y0 + y1) / 2, z - 0.05), (x1 - x0, y1 - y0, 0.1), None, part="boards")


def book_row(st, m, width, rng, height=0.27, depth=0.18):
    """Spines facing -Y, from x=0 rightward."""
    x = 0.0
    while x < width - 0.025:
        w = rng.uniform(0.022, 0.055)
        h = height * rng.uniform(0.68, 1.0)
        colour = rng.choice(BOOKS)
        lean = rng.choice([0] * 9 + [9])
        bm = m @ T(x + w / 2, 0, h / 2) @ R("y", lean)
        g = st.group()
        st.box((0, 0, 0), (w * 0.94, depth, h), colour, bm, part="slab", group=g)
        st.box((0, -depth / 2 - 0.001, h * 0.28), (w * 0.86, 0.004, 0.012), (0.86, 0.74, 0.45), bm,
               part="slab", flags=NOLINE, group=g)
        x += w + (0.02 if lean else 0.0)


@thing(lambda m, *a: f"bookshelf@{m[0, 3]:.2f},{m[1, 3]:.2f}")
def bookshelf(st, m, width, shelves, seed, top=True):
    """A bookcase standing at m's origin (bottom left), spines toward -Y."""
    rng = random.Random(seed)
    step = 0.36
    h = shelves * step
    m = T(0, 0, 0.016) @ m
    for x in (0, width):
        st.box((x, 0, h / 2), (0.04, 0.24, h), WOOD, m)
    st.box((width / 2, 0.12, h / 2), (width, 0.02, h), WOOD_D, m, part="slab", flags=NOLINE)
    for i in range(shelves + 1):
        st.box((width / 2, 0, i * step), (width, 0.24, 0.03), WOOD, m)
    for i in range(shelves):
        book_row(st, m @ T(0.03, -0.01, i * step + 0.016), width - 0.05, rng)
    if top:
        book_stack(st, m @ T(width * 0.3, 0, h + 0.015), 3, seed + 7)


@thing(lambda m, *a: f"books@{m[0, 3]:.2f},{m[1, 3]:.2f}")
def book_stack(st, m, n, seed, w=0.27, d=0.20):
    """A column of books lying flat. Returns its height."""
    rng = random.Random(seed)
    z = 0.0
    for _ in range(n):
        h = rng.uniform(0.032, 0.065)
        bm = m @ T(rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.02), z + h / 2) @ R("z", rng.uniform(-11, 11))
        bw, bd = w * rng.uniform(0.82, 1.08), d * rng.uniform(0.85, 1.1)
        colour = rng.choice(BOOKS)
        g = st.group()
        st.box((0, 0, 0), (bw, bd, h), colour, bm, group=g)
        st.box((0.006, -0.006, 0), (bw - 0.004, bd - 0.004, h * 0.62), (0.95, 0.91, 0.80), bm, part="slab", group=g)
        z += h
    return z


@thing("window")
def window(st, x, y, z, scale=1.0, sky=(0.82, 0.89, 0.92)):
    m = T(x, y, z) @ S(scale, 1, scale)
    st.put("frame", m, flags=NOSHADOW)
    st.box((0, -0.07, -0.76), (1.34, 0.22, 0.05), WHITE, m, flags=NOSHADOW)
    st.box((0, 0.20, 0), (1.3, 0.02, 1.5), sky, m, part="slab", flags=EMISSIVE | NOSHADOW)


@thing("window")
def night_city(st, x, y, z, scale=1.0):
    window(st, x, y, z, scale, sky=(0.16, 0.20, 0.36))
    rng = random.Random(5)
    for i in range(7):
        bw, bh = rng.uniform(0.13, 0.22), rng.uniform(0.35, 1.0)
        bx = -0.54 + i * 0.18
        st.box((x + bx * scale, y + 0.17, z + (-0.72 + bh / 2) * scale), (bw * scale, 0.01, bh * scale),
               (0.10, 0.12, 0.24), part="slab", flags=EMISSIVE | NOSHADOW)
        for r in range(int(bh / 0.1)):
            for c in (-1, 1):
                if rng.random() < 0.45:
                    st.box((x + (bx + c * bw * 0.22) * scale, y + 0.16, z + (-0.66 + r * 0.1) * scale),
                           (0.03 * scale, 0.01, 0.04 * scale), (1.0, 0.84, 0.42), part="slab",
                           flags=EMISSIVE | NOSHADOW | NOLINE)


@thing("biscuit")
def biscuit(st, m, quarter=False, butter=True, melt=0.0):
    g = st.group()
    if quarter:
        st.put("wedge", m, group=g)
        st.put("wedge_top", m, group=g)
    else:
        st.put("biscuit_body", m, group=g)
        st.put("biscuit_top", m, group=g)
    if butter:
        at = T(0.036, 0, 0) if quarter else I()
        st.put("butter", m @ at @ T(0, 0, 0.074 - 0.004 * melt) @ R("z", 20)
               @ S((0.6 if quarter else 1) * (1 + 0.3 * melt), (0.6 if quarter else 1) * (1 + 0.3 * melt), 1 - 0.4 * melt))


@thing("basket")
def heap(st, m, t=0.0):
    """A basket of biscuits."""
    g = st.group()
    st.put("basket", m, group=g)
    st.put("weave", m, group=g)
    rng = random.Random(3)
    for n, r, z in ((7, 0.130, 0.055), (5, 0.085, 0.105), (2, 0.040, 0.150)):
        for i in range(n):
            a = 2 * pi * i / n + rng.random()
            biscuit(st, m @ T(r * cos(a), r * sin(a), z) @ R("x", rng.uniform(-18, 18)) @ R("y", rng.uniform(-18, 18)), butter=False)


@thing(lambda x0, *a: f"counter@{x0:.2f}")
def counter(st, x0, x1, y, depth=0.55, h=0.88):
    cx, w = (x0 + x1) / 2, x1 - x0
    st.box((cx, y, h / 2 - 0.02), (w - 0.04, depth - 0.06, h - 0.04), (0.66, 0.52, 0.36))
    st.box((cx, y, h), (w, depth, 0.05), (0.80, 0.66, 0.46))
    n = max(int(w / 0.45), 1)
    for i in range(n):
        dx = x0 + (i + 0.5) * w / n
        st.box((dx, y - depth / 2 + 0.02, h * 0.45), (w / n - 0.08, 0.02, h * 0.62), (0.72, 0.58, 0.41))
        st.ball((dx + w / n * 0.28, y - depth / 2 - 0.005, h * 0.68), 0.018, (0.85, 0.68, 0.25))


def flour_dust(st, seed, x, y, z, rx, ry, n):
    rng = random.Random(seed)
    for _ in range(n):
        r = rng.uniform(0.004, 0.022)
        st.ball((x + rng.uniform(-rx, rx), y + rng.uniform(-ry, ry), z), (r * rng.uniform(1, 2), r, 0.0015), FLOUR, flags=NOLINE)

# ------------------------------------------------------------- the flat
def _wall_box(st, x0, y0, x1, y1, z0=0.0, z1=H, color=WALL):
    """A wall along a run from flat.py, its thickness pushed away from the middle of the flat."""
    if y0 == y1:
        out = 0.05 if y0 > -0.5 else -0.05
        centre, size = ((x0 + x1) / 2, y0 + out, (z0 + z1) / 2), (x1 - x0, 0.1, z1 - z0)
    else:
        out = 0.05 if x0 > (F.HALL[0] + F.HALL[2]) / 2 else -0.05
        if x0 == F.MAIN[2]:
            out = 0.0  # shared by the main room and the kitchen
        centre, size = (x0 + out, (y0 + y1) / 2, (z0 + z1) / 2), (0.1, y1 - y0, z1 - z0)
    st.box(centre, size, color, part="slab", flags=NOSHADOW)


def walls(st, cut):
    """cut: "south" leaves out everything from the main room's south wall on, "shared" the
    wall between the main room and the kitchen, for a camera standing on that side."""
    south, shared = "south" in cut, "shared" in cut
    with st.entity("room"):
        for x0, y0, x1, y1 in F.WALLS:
            if south and max(y0, y1) <= F.MAIN[1]:
                continue
            if shared and x0 == x1 == F.MAIN[2]:
                continue
            if x0 == x1 and y1 == F.MAIN[1] and F.HALL[0] <= x0 <= F.HALL[2]:
                y1 -= 0.1  # stop at the main room's wall, or their faces flicker against each other
            kitchen = min(x0, x1) >= F.KITCHEN[0] and not x0 == x1 == F.MAIN[2]
            _wall_box(st, x0, y0, x1, y1, color=KITCHEN_WALL if kitchen else WALL)
        # under and over the window, over the doorways
        _wall_box(st, F.WINDOW[0], 1.9, F.WINDOW[1], 1.9, 0.0, 0.80)
        _wall_box(st, F.WINDOW[0], 1.9, F.WINDOW[1], 1.9, 2.20, H)
        if not shared:
            _wall_box(st, F.MAIN[2], F.KITCHEN_DOOR[0], F.MAIN[2], F.KITCHEN_DOOR[1], 2.06)
        # under and over the bedroom window
        bx0, bx1 = F.BEDROOM_WINDOW
        _wall_box(st, bx0, F.BEDROOM[3], bx1, F.BEDROOM[3], 0.0, 0.80)
        _wall_box(st, bx0, F.BEDROOM[3], bx1, F.BEDROOM[3], 2.20, H)
        if not south:
            _wall_box(st, F.HALL[0], F.BEDROOM_DOOR[0], F.HALL[0], F.BEDROOM_DOOR[1], 2.06)
            _wall_box(st, F.HALL[2], F.BATH_DOOR[0], F.HALL[2], F.BATH_DOOR[1], 2.06)
            _wall_box(st, F.HALL_DOOR[0], F.MAIN[1], F.HALL_DOOR[1], F.MAIN[1], 2.06)
            _wall_box(st, F.FRONT_DOOR[0], F.HALL[1], F.FRONT_DOOR[1], F.HALL[1], 2.06)


@thing("door")
def inside_door(st, m):
    """An inside door, hinged at m's origin and reaching along +X."""
    brown = (0.55, 0.34, 0.22)
    if DOOR == "arch":
        st.put("door", m @ T(0.45, 0, 0), color=brown, group=900, flags=NOSHADOW)
        panels, knob = (0.90, 1.55), 1.20
    else:  # the bottom quarter (GAP m) is gone and the rest hangs on its hinges
        top = 2.05
        st.box((0.45, 0, (GAP + top) / 2), (0.90, 0.055, top - GAP), brown, m, group=900, flags=NOSHADOW)
        for z in (GAP + 0.16, top - 0.19):
            st.box((0.003, -0.012, z), (0.022, 0.012, 0.11), (0.30, 0.24, 0.18), m, flags=NOSHADOW)
        panels, knob = (GAP + 0.37, GAP + 1.0), GAP + 0.685
    for x in (0.25, 0.65):
        for z in panels:
            st.put("panel", m @ T(x, -0.012, z), group=st.group(), flags=NOSHADOW)
    st.put("knob", m @ T(0.80, -0.05, knob))


@thing("door")
def front_door(st, m):
    st.box((0.45, 0, 1.025), (0.90, 0.055, 2.05), (0.90, 0.88, 0.84), m, group=900, flags=NOSHADOW)
    st.put("knob", m @ T(0.79, 0.06, 1.05))


@thing("armchair")
def armchair(st, m, glasses=True):
    for part in ("chair_base", "chair_back", "chair_arms"):
        st.put(part, m)
    g = st.group()  # the folded cardigan over one arm
    st.box((-0.38, -0.06, 0.665), (0.23, 0.36, 0.05), (0.42, 0.55, 0.45), m, group=g, pattern=5)
    st.box((-0.485, -0.06, 0.55), (0.04, 0.34, 0.24), (0.42, 0.55, 0.45), m, group=g, pattern=5)
    if glasses:  # on the open book on the seat
        for s in (-1, 1):
            st.box((s * 0.085, -0.10, 0.438), (0.17, 0.22, 0.022), (0.97, 0.94, 0.85), m @ R("y", s * 0.5))
        reading_glasses(st, m @ T(0, -0.12, 0.466))


@thing("glasses")
def reading_glasses(st, m):
    for s in (-1, 1):
        st.put("ring", m @ T(s * 0.045, 0, 0) @ S(0.034, 0.034, 0.05), INK)
        st.curve([(s * 0.079, 0, 0), (s * 0.095, 0.10, 0.004)], 0.003, INK, m)
    st.curve([(-0.011, 0, 0.004), (0.011, 0, 0.004)], 0.003, INK, m)


@thing("sofa")
def sofa(st):
    x0, y0, x1, y1 = F.SOFA
    m = T((x0 + x1) / 2, (y0 + y1) / 2, 0) @ R("z", -90) @ S((y1 - y0) / 2.28, (x1 - x0) / 0.82, 1)
    for part in ("sofa_seat", "sofa_back", "sofa_arms"):
        st.put(part, m)


@thing("fridge")
def fridge(st):
    x0, y0, x1, y1 = F.FRIDGE
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    st.box((cx, cy, 0.78), (x1 - x0, y1 - y0, 1.56), (0.93, 0.93, 0.90))
    st.box((x0 - 0.004, cy, 1.08), (0.012, y1 - y0, 0.012), (0.55, 0.55, 0.56), part="slab")
    for z, h in ((1.30, 0.28), (0.72, 0.45)):  # handles on the side away from the hinge
        st.box((x0 - 0.02, y1 - 0.09, z), (0.035, 0.035, h), (0.62, 0.62, 0.64))


def _slab(st, r, z0, z1, colour, **kw):
    """A box on a rectangle from flat.py, between two heights."""
    x0, y0, x1, y1 = r
    st.box(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0), colour, **kw)


def bedroom(st, night=False):
    x0, y0, x1, y1 = F.BED
    with st.entity("bed"):
        _slab(st, F.BED, 0.0, 0.28, WOOD_D)
        _slab(st, (x0 + 0.02, y0 + 0.02, x1 - 0.02, y1 - 0.02), 0.28, 0.48, WHITE)
        _slab(st, (x0 + 0.62, y0, x1, y1), 0.47, 0.52, (0.69, 0.40, 0.37))  # the cover, turned down
        _slab(st, (x0, y0, x0 + 0.05, y1), 0.0, 0.95, WOOD)
        for y in (y0 + 0.14, (y0 + y1) / 2 + 0.04):
            _slab(st, (x0 + 0.10, y, x0 + 0.50, y + 0.52), 0.47, 0.58, (0.97, 0.95, 0.90))
    nx0, ny0, nx1, ny1 = F.NIGHTSTAND
    with st.entity("nightstand"):
        _slab(st, F.NIGHTSTAND, 0.0, 0.52, WOOD)
    book_stack(st, T((nx0 + nx1) / 2, (ny0 + ny1) / 2, 0.522), 3, 81, 0.24, 0.18)
    wx0, wy0, wx1, wy1 = F.WARDROBE
    with st.entity("wardrobe"):
        _slab(st, F.WARDROBE, 0.0, 1.95, WOOD)
        for s in (-1, 1):
            cx = (wx0 + wx1) / 2 + s * (wx1 - wx0) / 4
            st.box((cx, wy1 + 0.006, 1.00), ((wx1 - wx0) / 2 - 0.08, 0.012, 1.75), WOOD_D)
            st.ball(((wx0 + wx1) / 2 + s * 0.06, wy1 + 0.028, 1.02), 0.022, (0.85, 0.68, 0.25))
    sx0, sy0, sx1, sy1 = F.BEDROOM_SHELF
    bookshelf(st, T(sx0, (sy0 + sy1) / 2, 0), sx1 - sx0, 4, 41)
    for (x, y), n in zip(((-4.30, -1.05), (-2.55, -1.55)), (7, 4)):
        book_stack(st, T(x, y, 0), n, 80 + n)
    bx0, bx1 = F.BEDROOM_WINDOW
    (night_city if night else window)(st, (bx0 + bx1) / 2, F.BEDROOM[3] - 0.08, 1.50)


def bathroom(st):
    x0, y0, x1, y1 = F.TUB
    with st.entity("tub"):
        _slab(st, F.TUB, 0.0, 0.10, WHITE)
        for r in ((x0, y0, x1, y0 + 0.07), (x0, y1 - 0.07, x1, y1),
                  (x0, y0 + 0.07, x0 + 0.07, y1 - 0.07), (x1 - 0.07, y0 + 0.07, x1, y1 - 0.07)):
            _slab(st, r, 0.10, 0.52, WHITE)
        st.stick((x1 - 0.035, (y0 + y1) / 2, 0.52), (x1 - 0.035, (y0 + y1) / 2, 0.66), 0.018, (0.66, 0.68, 0.70))
    x0, y0, x1, y1 = F.TOILET
    cy = (y0 + y1) / 2
    with st.entity("toilet"):
        _slab(st, (x1 - 0.16, y0, x1, y1), 0.36, 0.78, WHITE)
        _slab(st, (x0 + 0.10, cy - 0.10, x1, cy + 0.10), 0.0, 0.30, WHITE)
        st.ball((x0 + 0.20, cy, 0.34), (0.20, 0.17, 0.09), WHITE)
    x0, y0, x1, y1 = F.SINK
    with st.entity("sink"):
        st.stick(((x0 + x1) / 2, (y0 + y1) / 2 + 0.06, 0.0), ((x0 + x1) / 2, (y0 + y1) / 2 + 0.06, 0.78), 0.07, WHITE)
        _slab(st, F.SINK, 0.76, 0.88, WHITE)
        st.stick(((x0 + x1) / 2, y1 - 0.05, 0.88), ((x0 + x1) / 2, y1 - 0.05, 1.00), 0.015, (0.66, 0.68, 0.70))


def kitchen(st):
    with st.entity("counter@north"):
        x0, y0, x1, y1 = F.COUNTERS[0]
        counter.__wrapped__(st, x0, x1, (y0 + y1) / 2, y1 - y0)
    for i, (x0, y0, x1, y1) in enumerate(F.COUNTERS[1:]):
        with st.entity(f"counter@{i}"):
            st.box(((x0 + x1) / 2, (y0 + y1) / 2, 0.43), (x1 - x0, y1 - y0, 0.86), (0.66, 0.52, 0.36))
            st.box(((x0 + x1) / 2, (y0 + y1) / 2, 0.885), (x1 - x0, y1 - y0, 0.05), (0.80, 0.66, 0.46))
    with st.entity("table"):
        x0, y0, x1, y1 = F.TABLE
        st.box(((x0 + x1) / 2, (y0 + y1) / 2, 0.855), (x1 - x0, y1 - y0, 0.05), (0.80, 0.66, 0.46))
        for x in (x0 + 0.04, x1 - 0.04):
            for y in (y0 + 0.04, y1 - 0.04):
                st.box((x, y, 0.415), (0.05, 0.05, 0.83), WOOD)
    with st.entity("room"):  # tiles over the north counter
        for i in range(15):
            for j in range(3):
                st.box((2.28 + i * 0.19, F.KITCHEN[3] - 0.006, 1.05 + j * 0.19), (0.18, 0.012, 0.18),
                       (0.88, 0.93, 0.92), part="slab", flags=NOSHADOW)
    for x, seed in ((2.35, 71), (3.55, 72)):
        st.box((x + 0.40, F.KITCHEN[3] - 0.11, 1.83), (0.84, 0.22, 0.03), WOOD, flags=NOSHADOW)
        book_row(st, T(x, F.KITCHEN[3] - 0.11, 1.845), 0.80, random.Random(seed))
    fridge(st)


@thing("stairs")
def stairs(st):
    """Down from the landing, toward -Y."""
    y0, z0 = STAIR_FOOT
    cx = (F.FRONT_DOOR[0] + F.FRONT_DOOR[1]) / 2
    for i in range(STEPS):
        h = STEP_RISE * (i + 1)
        st.box((cx, y0 + STEP_RUN * (i + 0.5), z0 + h / 2), (2.6, STEP_RUN, h), (0.56, 0.38, 0.26), part="slab")
        st.box((cx, y0 + STEP_RUN * i + 0.02, z0 + h + 0.006), (2.6, 0.06, 0.025), (0.72, 0.52, 0.34))
    for s in (-1, 1):
        x = cx + s * 1.24
        for i in range(STEPS):
            st.stick((x, y0 + STEP_RUN * i + 0.1, z0 + STEP_RISE * (i + 1)),
                     (x, y0 + STEP_RUN * i + 0.1, z0 + STEP_RISE * (i + 1) + 0.75), 0.016, WOOD_D)
        st.stick((x, y0 + 0.1, z0 + STEP_RISE + 0.75), (x, F.LANDING[1], 0.80), 0.035, WOOD)


def stairwell(st, back=False):
    """The landing outside the front door. back: the far wall, for a camera inside looking out."""
    cx = (F.FRONT_DOOR[0] + F.FRONT_DOOR[1]) / 2
    y0, z0 = STAIR_FOOT
    with st.entity("room"):
        for s in (-1, 1):
            st.box((cx + s * 1.53, (y0 - 2.0 + F.HALL[1]) / 2, (z0 + H) / 2), (0.1, F.HALL[1] - y0 + 2.0, H - z0),
                   STAIR_WALL, part="slab", flags=NOSHADOW)
            # the flat's outside wall, either side of the hall
            x0, x1 = sorted((cx + s * 0.70, cx + s * 1.48))
            st.box(((x0 + x1) / 2, F.HALL[1] + 0.05, H / 2), (x1 - x0, 0.1, H), STAIR_WALL, part="slab", flags=NOSHADOW)
        st.box((cx, y0 - 1.0, z0 - 0.05), (3.0, 2.0, 0.1), None, part="boards")
        if back:
            st.box((cx, y0 - 1.0, (z0 + H) / 2), (3.0, 0.1, H - z0), STAIR_WALL, part="slab", flags=NOSHADOW)
    stairs(st)


def the_flat(st, night=False, cut=(), glasses="chair", hall_door="open", front="closed", window_is="sky"):
    """Everything that is always there.

    glasses: "chair", or "sill" once somebody has sat down in the armchair.
    hall_door, front: "open" or "closed". window_is: "sky" draws the sky in the glass,
    "open" leaves it clear for a shot that stages the street.
    """
    for i, (x0, y0, x1, y1) in enumerate(F.FLOORS):
        if not ("south" in cut and i >= 2 and (x0, y0, x1, y1) != F.BEDROOM):
            floor(st, x0, x1, y0, y1)
    walls(st, cut)
    if window_is == "sky":
        (night_city if night else window)(st, 0, 1.92, 1.50)
    else:
        with st.entity("window"):
            st.put("frame", T(0, 1.92, 1.50), flags=NOSHADOW)
    with st.entity("sill"):
        st.box((0, 1.86, 0.80), (1.36, 0.30, 0.05), WHITE)
    book_stack(st, T(-0.48, 1.80, 0.826), 4, 77, 0.22, 0.14)
    book_stack(st, T(0.475, 1.775, 0.826), 3, 78, 0.22, 0.14)
    bookshelf(st, T(-1.80, 1.76, 0), 1.02, 6, 11)
    bookshelf(st, T(0.74, 1.76, 0), 1.10, 6, 23)
    bookshelf(st, T(-1.86, 0.45, 0) @ R("z", 90), 1.14, 5, 31)
    st.put("radiator", T(0, 1.79, 0), flags=NOSHADOW)
    for i, ((x, y), n) in enumerate(zip(F.STACKS, (10, 6, 5))):
        book_stack(st, T(x, y, 0), n, 40 + i)
    ax, ay, yaw = F.ARMCHAIR
    armchair(st, T(ax, ay, 0) @ R("z", yaw) @ S(0.88), glasses=glasses == "chair")
    if glasses == "sill":
        reading_glasses(st, T(0.22, 1.755, 0.842))
    sofa(st)
    hx, fx = F.HALL_DOOR[0], F.FRONT_DOOR[0]
    if "south" not in cut:
        inside_door(st, T(hx + 0.012, F.MAIN[1], 0) @ R("z", 90 if hall_door == "open" else 0))
        front_door(st, T(fx, F.HALL[1], 0) @ R("z", 100 if front == "open" else 0))
        # the bedroom and bathroom doors are kept shut; James goes under them
        inside_door(st, T(F.HALL[0] - 0.05, F.BEDROOM_DOOR[0], 0) @ R("z", 90))
        inside_door(st, T(F.HALL[2] + 0.05, F.BATH_DOOR[1], 0) @ R("z", -90))
        bathroom(st)
    if "shared" not in cut:
        inside_door(st, T(F.MAIN[2] + 0.05, F.KITCHEN_DOOR[0] + 0.04, 0))
    kitchen(st)
    bedroom(st, night)
