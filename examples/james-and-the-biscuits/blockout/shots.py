"""The ten frames of James and the Biscuits as 3D shots. Edit numbers, re-render.

Each shot is a function of (stage, t) returning the camera and light for time t.
All ten happen in one flat: sets.py builds it, flat.py holds its layout, and a
shot only places actors, props and a camera.
World: metres, Z up, x east, y toward the window. Characters face +X at yaw 0,
so yaw -90 faces a camera that looks toward +Y.
"""
import random
import sys
from math import copysign, exp, pi, sin, cos

import lib
from lib import *
from sets import *
from sets import F

sys.path.insert(0, str(HERE / "blender"))
import walkcat  # noqa: E402

RIGGED = {"02": "walk", "06": "knead"}  # shots drawn with the rigged James, and which motion
SITTING = ("03", "04", "05", "07", "08", "09")  # shots with a sitting James
SLEEPING = ("01", "10")  # and with him asleep
ACTORS = {}  # filled by prepare()
KNEAD_HZ = 1.0
HALL_X = (F.HALL[0] + F.HALL[2]) / 2


def prepare(assets, slugs):
    """Loads what only some shots need, before any of them is staged."""
    for shot, rig in RIGGED.items():
        if any(s.startswith(shot) for s in slugs):
            ACTORS[shot] = walkcat.Walker(assets, rig)
    if any(s.startswith(SITTING) for s in slugs):
        lib.SIT_BODY[:] = walkcat.Walker(assets, "sit").names[0]
    if any(s.startswith(SLEEPING) for s in slugs):
        lib.CURL_BODY[:] = walkcat.Walker(assets, "curl").names[0]


def variant(slug):
    """Added to a shot's file name so the two doors do not overwrite each other."""
    return ".arch-door" if slug.startswith("02") and DOOR == "arch" else ""
SOFA_SEAT = ((F.SOFA[0] + F.SOFA[2]) / 2 - 0.07, (F.KITCHEN_DOOR[0] + F.KITCHEN_DOOR[1]) / 2)  # where James kneads


# ------------------------------------------------------------- 01
def shot_flat(st, t):
    the_flat(st)
    jx, jy = F.JAMES_STACK
    h = book_stack(st, T(jx, jy, 0), 13, 9, 0.40, 0.32)
    cat_curled(st, T(jx, jy, h), breath=wave(t, 0.3))
    rng = random.Random(1)
    for _ in range(46):  # dust in the window light
        x, y, z, ph = rng.uniform(-0.9, 0.7), rng.uniform(0.2, 1.6), rng.uniform(0.5, 2.0), rng.random()
        st.ball((x + 0.05 * wave(t, 0.08, ph), y, z - 0.015 * t + 0.02 * wave(t, 0.12, ph)), 0.0045,
                (1.0, 0.98, 0.86), flags=EMISSIVE | NOSHADOW | NOLINE)
    u = ease(t, 0, 7)
    return cam((-0.10, -1.60 + 0.22 * u, 1.42), (0.05, 0.45, 0.86), 60)


# ------------------------------------------------------------- the doors
def shot_doors(st, t):
    the_flat(st, hall_door="closed")
    for i, (x, y, n) in enumerate(((-0.57, -0.30, 8), (0.57, -0.30, 5), (-0.57, -1.30, 4), (0.57, -1.35, 9))):
        book_stack(st, T(HALL_X + x, F.MAIN[1] + y, 0) @ R("z", 90), n, 60 + i)

    # James walks out under the door and stops
    blink = 0.0 if 5.8 < t < 6.1 else 1.0
    ACTORS["02"](st, T(HALL_X, F.MAIN[1] + 0.50, 0) @ FACE, t, eyes=blink)
    return cam((HALL_X + 0.18, F.MAIN[1] - 1.88, 0.68), (HALL_X, F.MAIN[1], 0.62), 58, sun_dir=(-0.2, -0.8, 0.55),
               lamps=(((HALL_X, -3.2, 2.3), (0.22, 0.17, 0.10), 0.9),))


# ------------------------------------------------------------- the quiet
def shot_quiet(st, t):
    the_flat(st, window_is="open")
    jx, jy = F.JAMES_STACK
    book_stack(st, T(jx, jy, 0), 13, 9, 0.40, 0.32)
    cat_sitting(st, T(-0.02, 1.735, 0.826) @ R("z", 42), head_yaw=-6 + 5 * wave(t, 0.09), head_pitch=8,
                eyes=0.0 if t > 1.5 else 0.7, wrap=False, wag=0.75 * t)

    # outside the glass
    ledge_y = 2.09
    with st.entity("sill"):
        st.box((0, ledge_y, 0.80), (1.36, 0.16, 0.05), (0.72, 0.68, 0.62))
    with st.entity("pigeon"):
        peck = max(wave(t, 0.45), 0) ** 6
        pm = T(0.34, ledge_y, 0.825) @ R("z", 180)
        g = st.group()
        st.ball((0, 0, 0.075), (0.085, 0.048, 0.048), (0.42, 0.47, 0.58), pm, group=g)
        st.stick((-0.06, 0, 0.08), (-0.16, 0, 0.065), 0.024, (0.30, 0.34, 0.45), pm, group=g)
        head = V(0.070 + 0.035 * peck, 0, 0.140 - 0.070 * peck)
        st.stick((0.045, 0, 0.09), head, 0.026, (0.34, 0.45, 0.46), pm, group=g)
        st.ball(head, 0.030, (0.35, 0.40, 0.52), pm, group=g)
        st.stick(head + V(0.022, 0, -0.004), head + V(0.055, 0, -0.014), 0.008, (0.85, 0.62, 0.30), pm, part="limb")
        st.ball(head + V(0.018, -0.022, 0.006), 0.005, INK, pm, flags=NOLINE)
        for s in (-1, 1):
            st.stick((0.0, s * 0.02, 0.035), (0.01, s * 0.022, 0.0), 0.005, (0.80, 0.45, 0.35), pm)

    with st.entity("street"):
        street = -2.1
        st.box((0, 8.9, street - 0.1), (30, 9, 0.2), (0.62, 0.62, 0.64), part="slab")
        st.box((0, 10.7, street + 0.02), (30, 3.2, 0.08), (0.80, 0.76, 0.68))
        for i in range(-7, 8):
            st.box((i * 1.3, 9.1, street + 0.015), (0.6, 0.12, 0.01), WHITE, part="slab", flags=NOLINE)
    with st.entity("buildings"):
        rng = random.Random(8)
        for x, w, h, col in ((-6.4, 3.6, 7.5, None), (-2.4, 4.2, 4.4, (0.78, 0.60, 0.42)), (2.0, 4.4, 5.6, None),
                             (6.3, 4.0, 4.0, (0.56, 0.44, 0.46))):
            st.box((x, 13.1, street + h / 2), (w - 0.1, 1.2, h), col, part="brick", flags=NOSHADOW)
            for r in range(int(h / 1.05)):
                for c in range(3):
                    wx = x - w / 3 + c * w / 3
                    st.box((wx, 12.45, street + 1.0 + r * 1.0), (0.55, 0.08, 0.66), (0.93, 0.90, 0.82), flags=NOSHADOW)
                    st.box((wx, 12.40, street + 1.0 + r * 1.0), (0.44, 0.04, 0.55),
                           (0.30, 0.38, 0.48) if rng.random() > 0.2 else (0.95, 0.80, 0.45), part="slab", flags=NOSHADOW)
    with st.entity("buildings"):
        tx, tz = 1.5, street + 5.6
        for dx in (-0.35, 0.35):
            st.stick((tx + dx, 12.9, tz), (tx + dx * 0.8, 12.9, tz + 0.55), 0.04, WOOD_D)
        st.put("tank", T(tx, 12.9, tz + 0.5) @ S(0.75), flags=NOSHADOW)

    with st.entity("taxi"):
        taxi = T(-6.0 + 1.55 * t, 8.5, street + 0.20)
        g = st.group()
        st.put("taxi_body", taxi, group=g)
        st.put("taxi_glass", taxi)
        st.box((-0.02, 0, 0.80), (0.28, 0.2, 0.12), (0.98, 0.93, 0.70), taxi)
        for x in (-0.62, 0.62):
            for y in (-0.36, 0.36):
                st.put("wheel", taxi @ T(x, y, 0.02))
    for i, (who, x0, v, y) in enumerate((("mei", -3.4, 0.45, 10.45), ("theo", -0.6, -0.30, 11.32),
                                         ("amara", 2.8, -0.50, 9.9), ("dev", 4.6, -0.40, 11.94), ("delgado", -5.0, 0.35, 9.3))):
        x = x0 + v * t
        swing = wave(t, 0.9, i * 0.2) * 0.18
        person(st, who, T(x, y, street + 0.06) @ R("z", 0 if v > 0 else 180), coat=True, lean=4,
               hands=((0.02 + swing, 0.28, 0.0), (0.02 - swing, -0.28, 0.0)), shake=abs(swing) * 0.1)
    u = ease(t, 0, 7)
    return cam((-0.36 + 0.08 * u, -0.02 + 0.20 * u, 1.64), (0.02, 1.96, 1.00), 54, sun_dir=(0.3, -0.55, 0.7))


# ------------------------------------------------------------- guests
def shot_guests(st, t):
    the_flat(st, front="open")
    stairwell(st, back=True)

    # (dx from the hall's middle, y): the two shorter ones in front
    order = (("amara", -0.30, -4.55), ("mei", -0.25, -3.45), ("dev", 0.31, -4.88), ("theo", 0.31, -3.85))
    for i, (who, dx, y) in enumerate(order):
        # nobody climbs: each one shoots up from the stairs, stops dead and wobbles.
        # The two who stop furthest in go first, so nobody slides through anybody.
        go = 1.1 + 0.42 * ("mei", "theo", "amara", "dev").index(who)
        if t < go:
            continue
        u = min((t - go) / 0.38, 1.0)
        yy = y - (1 - u) ** 2 * (y + 7.0)  # from y = -7, well down the flight
        stopped = max(t - go - 0.38, 0.0)
        wobble = sin(2 * pi * 2.6 * stopped) * exp(-4.5 * stopped)
        z = min(0.0, (yy + 5.1) * STEP_RISE / STEP_RUN) + 0.33 * (1 - u) + 0.03 * (1 - u) ** 0.25  # just clear of the treads
        # through the middle of the doorway, spreading out once inside (the back two stop outside it)
        x = dx if y < F.HALL[1] else dx + (copysign(0.07, dx) - dx) * (1 - ease(yy, F.HALL[1] + 0.02, y))
        bob = abs(wave(t, 1.4, i * 0.21)) * 0.004
        hold = ((0.32, 0.11, 0.10), (0.32, -0.11, 0.10))
        if who == "mei":
            hold = ((0.31, 0.06, 0.12), (0.31, -0.09, 0.14))
        if who == "theo":
            hold = ((0.30, 0.12, 0.10), (0.33, -0.10, 0.18))
        _, upper = person(st, who, T(HALL_X + x, yy, z + bob) @ R("z", 90), coat=True, hands=hold,
                          lean=-9 * (u < 1) + 8 * wobble, head_pitch=13 + 10 * wobble,
                          head_yaw=4 * wave(t, 0.3, i * 0.3),
                          mouth_open=max(wave(t, 1.7, i * 0.37), 0) if 3.1 < t < 5.0 and i % 2 == 0 else 0.0)
        with st.entity(who):
            if who == "amara":
                st.put("sack", upper @ T(0.36, 0, 0.00) @ R("z", 90) @ S(1.05), FLOUR)
                st.box((0.445, 0, 0.13), (0.01, 0.11, 0.07), (0.40, 0.56, 0.78), upper, part="slab")
            elif who == "mei":
                st.put("carton", upper @ T(0.34, -0.02, 0.05))
                st.put("carton_top", upper @ T(0.34, -0.02, 0.05))
            elif who == "dev":
                st.put("grocery", upper @ T(0.37, 0, -0.03) @ R("z", 90))
                for dx, dy, c in ((0.0, -0.05, (0.45, 0.62, 0.28)), (0.02, 0.05, (0.86, 0.45, 0.20)), (-0.03, 0.01, (0.45, 0.62, 0.28))):
                    st.ball((0.37 + dx, dy, 0.29), 0.055, c, upper)
            else:
                st.box((0.36, -0.02, 0.21), (0.09, 0.15, 0.06), (1.0, 0.88, 0.36), upper)
                st.box((0.36, -0.02, 0.21), (0.094, 0.05, 0.064), (0.40, 0.56, 0.78), upper, part="slab")
    look = ease(t, 1.15, 1.5)  # James looks up with a start
    cat_sitting(st, T(HALL_X + 0.04, -3.12, 0) @ R("z", 232), head_yaw=4 + 12 * ease(t, 3.9, 4.7), head_pitch=-22 * look,
                eyes=0.0 if 5.0 < t < 5.2 else 1.0, sway=wave(t, 0.5), tail_side=-1)
    return cam((HALL_X + 0.05, -0.70, 2.00), (HALL_X, -4.0, 0.70), 58, sun_dir=(-0.3, 0.6, 0.7),
               lamps=(((HALL_X, -3.0, 2.3), (0.34, 0.24, 0.10), 1.0), ((HALL_X, -4.5, 2.3), (0.34, 0.24, 0.10), 1.0)))


# ------------------------------------------------------------- the rule
def shot_rule(st, t):
    the_flat(st, cut=("shared",))
    top = 0.88
    work = (F.TABLE[0] + F.TABLE[2]) / 2
    at = F.TABLE[2] + 0.20          # where the three stand, behind the table
    west = R("z", 180)
    # refrigerator, with James on top
    cat_sitting(st, T(F.FRIDGE[0] + 0.30, (F.FRIDGE[1] + F.FRIDGE[3]) / 2, 1.56) @ R("z", 195), head_pitch=24,
                head_yaw=22 * wave(t, 0.14), eyes=0.0 if 3.9 < t < 4.1 else 1.0,
                sway=wave(t, 0.4), tail_side=1)

    # Amara cuts cold butter into flour
    a = wave(t, 1.6)
    person(st, "amara", T(at, -0.12, 0) @ west, lean=12, head_pitch=14, apron=(0.34, 0.46, 0.66),
           hands=((0.40, 0.09, 0.07 + 0.03 * max(a, 0)), (0.40, -0.09, 0.07 + 0.03 * max(-a, 0))))
    with st.entity("bowl"):
        st.put("bowl", T(work, -0.15, top) @ S(1.2))
        st.ball((work, -0.15, top + 0.055), (0.13, 0.13, 0.035), FLOUR)
        for i in range(5):
            st.box((work - 0.03 + 0.02 * (i % 3), -0.19 + 0.02 * i, top + 0.095), (0.03, 0.03, 0.025), (1.0, 0.88, 0.40))
    # Mei cuts squares
    c = max(wave(t, 0.7, 0.3), 0)
    person(st, "mei", T(at, -0.66, 0) @ west, lean=12, head_pitch=18, head_yaw=-6,
           hands=((0.40, 0.10, 0.055), (0.41, -0.06, 0.155 - 0.10 * c)))
    with st.entity("dough"):
        st.box((work, -0.66, top + 0.028), (0.22, 0.26, 0.055), (0.96, 0.89, 0.70))
    for k in (-0.045, 0.045):
        st.box((work, -0.66 + k, top + 0.057), (0.22, 0.006, 0.003), WOOD, part="slab", flags=NOLINE)
    with st.entity("knife"):
        st.box((work - 0.03, -0.58, top + 0.175 - 0.13 * c), (0.14, 0.015, 0.05), (0.75, 0.77, 0.80))
    # Dev folds and pats the slab
    d = wave(t, 0.8)
    person(st, "dev", T(at, -1.24, 0) @ west, lean=13 + 3 * d, head_pitch=14,
           hands=((0.40, 0.11, 0.055 - 0.025 * max(d, 0)), (0.40 + 0.03 * max(d, 0), -0.11, 0.055 - 0.025 * max(d, 0))))
    with st.entity("dough"):
        st.box((work, -1.24, top + 0.035 - 0.006 * max(d, 0)), (0.24, 0.32 + 0.02 * max(d, 0), 0.07), (0.96, 0.89, 0.70))
    # Theo greases a pan on the north counter
    s = wave(t, 0.9)
    person(st, "theo", T(3.38, 0.17, 0) @ R("z", 90), lean=15, head_pitch=16,
           hands=((0.40, 0.12, 0.07), (0.40 + 0.04 * cos(2 * pi * 0.9 * t), -0.10 + 0.06 * s, 0.07)))
    with st.entity("pan"):
        st.box((3.38, 0.72, 0.915), (0.42, 0.30, 0.02), (0.55, 0.57, 0.60))
        st.box((3.33 + 0.05 * s, 0.71 + 0.03 * cos(2 * pi * 0.9 * t), 0.940), (0.07, 0.05, 0.03), (1.0, 0.88, 0.40))
    # baked ones waiting on the south counter
    st.box((3.45, -1.80, 0.916), (0.16, 0.16, 0.012), (0.55, 0.57, 0.60))
    for i in range(2):
        for j in range(2):
            biscuit(st, T(3.412 + i * 0.075, -1.84 + j * 0.08, 0.922) @ S(0.68), butter=False)
    flour_dust(st, 81, work, -0.65, top + 0.001, 0.18, 0.72, 80)
    flour_dust(st, 82, 3.2, -0.65, 0.002, 0.45, 0.90, 60)
    for i in range(14):  # flour in the air
        ph = (t * 0.55 + i / 14) % 1.0
        st.ball((work, -0.15 + 0.10 * sin(i * 2.1), top + 0.10 + ph * 0.34), 0.012 * (1 - ph), FLOUR,
                flags=NOLINE | NOSHADOW, alpha=0.7)
    return cam((1.15 + 0.08 * ease(t, 0, 7), -0.62, 2.10), (3.95, -0.60, 1.04), 60, sun_dir=(-0.6, -0.3, 0.75),
               lamps=(((3.0, -0.6, 2.4), (0.30, 0.21, 0.09), 1.2),))


# ------------------------------------------------------------- making biscuits
def pillow_height(dx, dy, z0, dents):
    """Top of the pillow at world offset (dx, dy) from its centre, turned -90 as in shot 06;
    matches gen_shapes.py plus the renderer's dents."""
    u, v = min(abs(dy) / 0.36, 1.0), min(abs(dx) / 0.29, 1.0)
    z = z0 + 0.073 + 0.085 * ((1 - u ** 4) * (1 - v ** 4)) ** 0.5
    sx, sy = SOFA_SEAT
    for px, py, depth, r in dents:
        z -= depth * exp(-((sx + dx - px) ** 2 + (sy + dy - py) ** 2) / r ** 2)
    return z


def shot_biscuits(st, t):
    the_flat(st, glasses="sill")
    sx, sy = SOFA_SEAT
    cz = 0.40
    turn = R("z", -90)  # the camera looks east here, not north
    yaw = -154
    body = T(sx, sy, cz + 0.128) @ R("z", yaw)
    press = {"FL": max(-wave(t, KNEAD_HZ), 0), "FR": max(wave(t, KNEAD_HZ), 0)}
    dents = []
    for key, hx, s, depth in (("FL", 0.14, 1, 0.012 + 0.030 * press["FL"]), ("FR", 0.14, -1, 0.012 + 0.030 * press["FR"]),
                              ("BL", -0.11, 1, 0.014), ("BR", -0.11, -1, 0.014)):
        p = body @ V(hx, s * 0.052, 0, 1)
        dents.append((p[0], p[1], depth, 0.060))
        st.lines.append(f"dent {p[0]:.4f} {p[1]:.4f} {depth:.4f} 0.060")
    with st.entity("cushion"):
        st.put("pillow_top", T(sx, sy, cz) @ turn)
        st.put("pillow_under", T(sx, sy, cz) @ turn, group=st._group)
    ACTORS["06"](st, body, t, eyes=0.0)
    # ink creases fanning out from whichever paw is pressing
    for key, s in (("FL", 1), ("FR", -1)):
        k = press[key]
        if k > 0.25:
            paw = body @ V(0.14, s * 0.052, 0, 1)
            for a in (-70, -20, 35, 90):
                d = (R("z", yaw + a * s) @ V(1, 0, 0, 0))[:3]
                pts = [paw[:3] + d * r for r in (0.046, 0.066, 0.052 + 0.055 * k)]
                st.curve([V(p[0], p[1], pillow_height(p[0] - sx, p[1] - sy, cz, dents) + 0.001) for p in pts], 0.0016,
                         (0.30, 0.34, 0.32), flags=NOLINE | NOSHADOW)

    # Dev, seen through the kitchen door, works the dough in James's rhythm
    beat = wave(t, KNEAD_HZ)
    lp, rp = max(beat, 0), max(-beat, 0)
    tx = (F.TABLE[0] + F.TABLE[2]) / 2
    dy = -0.80
    person(st, "dev", T(F.TABLE[2] + 0.22, dy, 0) @ R("z", 180), lean=12 + 2 * abs(beat), head_pitch=8,
           hands=((0.36, 0.09, 0.16 - 0.07 * lp), (0.36, -0.09, 0.16 - 0.07 * rp)), smile=1.3)
    with st.entity("dough"):
        st.ball((tx, dy, 0.942 - 0.012 * abs(beat)), (0.13, 0.17 + 0.02 * abs(beat), 0.062 - 0.008 * abs(beat)), (0.96, 0.89, 0.70))
    flour_dust(st, 93, tx, dy, 0.882, 0.18, 0.40, 50)
    # Mei, in the gap behind the sofa, trying not to laugh
    shake = 0.012 * abs(wave(t, 3.2)) * (ease(t, 2.0, 2.4) * (1 - ease(t, 3.8, 4.2)) + ease(t, 5.6, 6.0))
    person(st, "mei", T(1.72, -0.22, 0) @ R("z", 196), shake=shake, head_pitch=12,
           hands=((0.20, 0.035, 0.59), (0.20, -0.035, 0.59)), eyes=0.0 if shake else 1.0)

    lamps = (((3.6, -0.6, 2.2), (0.34, 0.24, 0.10), 0.9),)
    if t >= 5.8:  # cut to the paws
        u = ease(t, 5.8, 9.5)
        return cam((sx - 0.82 + 0.05 * u, sy - 0.20 + 0.04 * u, cz + 0.54), (sx, sy, cz + 0.22), 46,
                   sun_dir=(-0.55, -0.45, 0.7), radius=1.6, lamps=lamps)
    u = ease(t, 0, 5.8)
    return cam((sx - 1.68 + 0.08 * u, sy - 0.04, 1.36), (sx + 0.45, sy, 0.85), 58, sun_dir=(-0.55, -0.45, 0.7), lamps=lamps)


# ------------------------------------------------------------- two and a quarter
def shot_plate(st, t):
    the_flat(st, glasses="sill")
    M = T(-0.92, 0.45, 0) @ R("z", 90)  # staged facing +Y, then turned to face west

    def turned(x, y, z):
        return tuple((M @ V(x, y, z, 1))[:3].tolist())

    top = 0.75
    with st.entity("table"):
        st.box((0, -0.04, top - 0.025), (1.10, 0.76, 0.05), (0.97, 0.95, 0.90), M)
        for x in (-0.5, 0.5):
            for y in (-0.36, 0.28):
                st.box((x, y, top / 2 - 0.03), (0.06, 0.06, top - 0.06), WOOD, M)
        for i in range(7):  # tablecloth stripes
            st.box((-0.44 + i * 0.147, -0.04, top + 0.0008), (0.022, 0.76, 0.001), (0.62, 0.72, 0.84), M, part="slab", flags=NOLINE | NOSHADOW)
    st.box((0.02, 0.45, 0.66), (0.40, 0.30, 0.10), (0.55, 0.33, 0.22), M)  # James's chair

    look = ease(t, 3.4, 4.2)
    cat_sitting(st, M @ T(0.02, 0.40, top - 0.002) @ FACE, head_yaw=-24 * look, head_pitch=16 * ease(t, 0.6, 1.6) * (1 - 0.7 * look),
                look=-look, eyes=0.0 if 2.6 < t < 2.8 else 1.0, sway=wave(t, 0.3) * (0.3 + look), tail_side=1)

    down = ease(t, 0.2, 2.0)
    away = ease(t, 2.7, 3.9)
    px, py, pz = 0.0, -0.10 - 0.10 * (1 - down), top + 0.13 * (1 - down)
    plate = M @ T(px, py, pz)
    with st.entity("plate"):
        st.put("plate", plate @ S(1.28, 1.28, 1.0))
        st.put("plate_rim", plate @ S(1.28, 1.28, 1.0), group=st._group)
    melt = ease(t, 1.5, 6.5)
    for name, at, quarter in (("biscuit-left", T(-0.108, 0.012, 0.008), False),
                              ("biscuit-middle", T(0.006, -0.014, 0.008), False),
                              ("quarter", T(0.088, 0.012, 0.008) @ R("z", -12), True)):
        with st.entity(name):
            biscuit(st, plate @ at, quarter=quarter, melt=melt)
    heap(st, M @ T(-0.36, 0.15, top))
    st.box((0.40, -0.12, top + 0.004), (0.022, 0.24, 0.006), (0.74, 0.76, 0.80), M)
    for i in range(9):  # steam
        ph = (t * 0.35 + i / 9) % 1.0
        st.ball(turned(-0.10 + 0.11 * (i % 2) + 0.018 * sin(6 * ph + i), py + 0.01, pz + 0.10 + 0.16 * ph),
                0.012 * sin(pi * ph) + 0.002, WHITE, flags=NOLINE | NOSHADOW | EMISSIVE, alpha=0.45)

    for s in (-1, 1):  # Mrs. Delgado's hands, mustard cuffs
        with st.entity("delgado"):
            rim = V(px + s * 0.222, py - 0.01, pz + 0.034)
            hand = rim + away * V(s * 0.34, -0.14, 0.14)
            elbow = hand + V(s * 0.34, -0.18, 0.10)
            g = st.group()
            st.stick(elbow, hand + (elbow - hand) * 0.22, 0.052, (0.82, 0.62, 0.14), M, part="rod", group=g, pattern=5)
            st.stick(hand + (elbow - hand) * 0.27, hand + (elbow - hand) * 0.20, 0.060, (0.70, 0.50, 0.10), M, group=g)
            skin = PEOPLE["delgado"]["skin"]
            hg = st.group()
            st.stick(hand + (elbow - hand) * 0.22, hand, 0.027, skin, M, group=hg)
            st.ball(hand, (0.040, 0.038, 0.020), skin, M, group=hg)
            for k in range(3):
                st.curve([hand + V(-s * 0.012, -0.022 + 0.022 * k, 0.004), hand + V(-s * 0.040, -0.022 + 0.024 * k, 0.002)],
                         0.0105, skin, M, group=st.group())
    u = ease(t, 0, 7)
    return cam(turned(0.0, -0.94 + 0.08 * u, 1.54 - 0.04 * u), turned(-0.04, 0.10, 0.89), 52, sun_dir=(0.35, -0.55, 0.75),
               radius=1.4, lamps=((tuple(turned(0.6, -0.2, 1.7)), (0.26, 0.17, 0.05), 0.8),))


# ------------------------------------------------------------- together
def seated(st, t, i, who, m):
    """A guest with a plate, eating and laughing. Delgado holds the basket."""
    bite = max(wave(t, 0.24, i * 0.21), 0) ** 3
    laugh = max(wave(t, 0.17, i * 0.43 + 0.3), 0) ** 4
    plate_hand = (0.32, 0.10, 0.04)
    other = V(0.30, -0.10, 0.10) * (1 - bite) + V(0.19, -0.035, 0.62) * bite
    if who == "delgado":
        plate_hand, other, bite = (0.34, 0.12, 0.10), V(0.34, -0.12, 0.10), 0.0
    _, upper = person(st, who, m, sit=0.40, hands=(plate_hand, tuple(other)), head_pitch=6 - 9 * laugh,
                      head_yaw=12 * wave(t, 0.11, i * 0.27), mouth_open=max(laugh, bite * 0.8),
                      eyes=0.0 if laugh > 0.35 else 1.0, smile=1.3, lean=-3 * laugh)
    with st.entity(who):
        if who == "delgado":
            heap(st, upper @ T(0.40, 0, 0.03) @ S(0.72))
        else:
            st.put("plate", upper @ T(0.34, 0.09, 0.07) @ S(0.62))
            biscuit(st, upper @ T(0.34, 0.11, 0.08) @ S(0.85))
            if bite > 0.05:
                st.put("biscuit_top", upper @ T(*(other + V(0.04, 0.02, 0.03))) @ S(0.8) @ T(0, 0, -0.06))


def shot_together(st, t):
    the_flat(st, night=True, cut=("south",), glasses="sill")
    with st.entity("lamp"):
        st.put("lamp_base", T(-1.40, 0.30, 0))
        st.put("lamp_shade", T(-1.40, 0.30, 0), flags=EMISSIVE | NOSHADOW)
    with st.entity("rug"):
        st.box((-0.10, -0.05, 0.006), (1.25, 1.5, 0.012), (0.72, 0.40, 0.34), part="slab")

    sx = (F.SOFA[0] + F.SOFA[2]) / 2 - 0.03
    sy = (F.SOFA[1] + F.SOFA[3]) / 2
    ax, ay, yaw = F.ARMCHAIR
    with st.entity("books@stool"):
        book_stack(st, T(-0.92, -0.45, 0), 8, 55, 0.36, 0.34)
    seats = (("delgado", T(-0.90, -0.45, 0) @ R("z", -8)),
             ("dev", T(sx, sy - 0.565, 0) @ R("z", 180)),
             ("mei", T(sx, sy, 0) @ R("z", 184)),
             ("amara", T(sx, sy + 0.55, 0) @ R("z", 190)),
             ("theo", T(ax, ay, 0) @ R("z", yaw - 90)))
    for i, (who, m) in enumerate(seats):
        seated(st, t, i, who, m)

    cx, cy = 0.02, -0.05
    st.put("cushion", T(cx, cy, 0.012) @ S(0.62, 0.66, 0.60), CUSHION)
    nod = max(wave(t, 0.22), 0)
    cat_sitting(st, T(cx, cy + 0.02, 0.102) @ FACE, head_yaw=18 * wave(t, 0.10), head_pitch=10 * nod,
                eyes=0.0 if nod > 0.2 else 0.8, sway=wave(t, 0.28), tail_side=-1)
    with st.entity("plate"):
        st.put("plate", T(cx + 0.02, cy - 0.34, 0.016) @ S(0.74, 0.74, 1.0))
        st.put("plate_rim", T(cx + 0.02, cy - 0.34, 0.016) @ S(0.74, 0.74, 1.0), group=st._group)
    biscuit(st, T(cx - 0.01, cy - 0.34, 0.024) @ R("z", -10), quarter=True)
    u = ease(t, 0, 8)
    return cam((-1.20, -3.45 + 0.25 * u, 2.45), (0.22, -0.05, 0.62), 56, night=True, sun_dir=(0.2, -0.5, 0.8),
               lamps=(((-1.30, 0.30, 1.50), (0.85, 0.58, 0.26), 1.25), ((0.4, -1.0, 2.1), (0.42, 0.27, 0.12), 1.3)))


# ------------------------------------------------------------- goodnight
def shot_goodnight(st, t):
    the_flat(st, night=True, glasses="sill", front="open")
    stairwell(st)
    y0, z0 = STAIR_FOOT
    lift = ease(t, 5.3, 6.4)
    cat_sitting(st, T(HALL_X, F.HALL[1] + 0.06, 0) @ FACE, head_pitch=14 + 8 * lift, eyes=0.0 if 3.0 < t < 3.7 else 1.0,
                head_yaw=10 * wave(t, 0.12), sway=wave(t, 0.3), tail_side=1)
    spots = (("amara", -0.82, 2, 82), ("mei", -0.55, 0, 86), ("dev", 0.55, 0, 94), ("theo", 0.82, 2, 98))
    for i, (who, x, step, yaw) in enumerate(spots):
        sway = wave(t, 1.15, i * 0.23)
        hi = ease(t, 0.3 + i * 0.3, 1.1 + i * 0.3)
        right = V(0.05, -0.28, 0.02) * (1 - hi) + V(0.10, -0.36 - 0.10 * sway, 0.82) * hi
        left = (0.06, 0.29, 0.02)
        if who == "theo":
            left = (0.26, 0.10, 0.10)
        turn = 66 * ease(t, 3.8, 4.8) * (1 if x < 0 else -1) * (1 if i in (1, 2) else 0)
        _, upper = person(st, who, T(HALL_X + x, y0 + STEP_RUN * step + 0.075, z0 + STEP_RISE * (step + 1) + 0.004) @ R("z", yaw), coat=True,
                          hands=(left, tuple(right)), head_pitch=-12, head_yaw=turn, mouth_open=max(wave(t, 1.3, i * 0.4), 0) * (1 if t < 4 else 0))
        if who == "theo":
            with st.entity(who):
                st.box((0.28, 0.08, 0.12), (0.16, 0.14, 0.09), (0.80, 0.82, 0.86), upper)
    u = ease(t, 0, 7)
    return cam((HALL_X, y0 - 2.05 - 0.20 * u, z0 + 2.45), (HALL_X, y0 + 2.2, z0 + 1.62), 46, night=True,
               sun_dir=(0.1, -0.7, 0.7),
               lamps=(((HALL_X, -3.0, 2.1), (1.05, 0.76, 0.36), 0.95), ((HALL_X, -0.6, 2.0), (0.85, 0.58, 0.28), 1.0),
                      ((HALL_X, -7.0, 1.4), (0.40, 0.30, 0.20), 1.3)))


# ------------------------------------------------------------- quiet again
def shot_quiet_again(st, t):
    the_flat(st, night=True, glasses="sill")
    h = book_stack(st, T(0, 0.15, 0), 13, 9, 0.40, 0.32)
    slow = ease(t, 0, 3)
    cat_curled(st, T(0, 0.15, h), breath=wave(t, 0.24) * (1.2 - 0.4 * slow))
    with st.entity("lamp"):
        st.put("lamp_base", T(1.55, 1.30, 0))
        st.put("lamp_shade", T(1.55, 1.30, 0), flags=EMISSIVE | NOSHADOW)
    st.put("cushion", T(-0.72, 0.35, 0.04) @ R("z", 28) @ R("y", 14) @ S(0.62), (0.50, 0.62, 0.46))
    rng = random.Random(4)
    for x, y, yaw in ((0.34, -0.36, 14), (0.22, -0.62, -8), (-0.86, -0.34, 28), (-1.15, -0.62, -20), (-0.70, -0.72, 6)):  # books knocked sideways
        st.box((0, 0, 0), (0.20, 0.14, 0.04), rng.choice(BOOKS), T(x, y, 0.021) @ R("z", yaw))
    with st.entity("plate"):
        st.put("plate", T(-0.40, -0.12, 0.002))
        st.put("plate_rim", T(-0.40, -0.12, 0.002), group=st._group)
        st.put("wedge_top", T(-0.43, -0.11, -0.037) @ R("z", 40) @ S(0.6, 0.6, 0.9))
    for i in range(70):
        x, y = rng.gauss(-0.15, 0.45), rng.gauss(-0.15, 0.28)
        r = rng.uniform(0.004, 0.011)
        st.ball((x, y, 0.0015), (r, r, 0.0015), (0.90, 0.70, 0.38), flags=NOLINE)
    u = ease(t, 0, 8)
    return cam((0.0, -1.53 - 0.34 * u, 1.45), (0, 0.45, 0.82), 62, night=True, sun_dir=(0.25, -0.5, 0.8),
               lamps=(((1.42, 1.12, 1.45), (1.0, 0.68, 0.30), 0.95),))


# Contacts that are meant to happen: (thing, thing, deepest allowed, in metres).
ALLOWED = [
    # built into one another
    ("room", "window", 0.06), ("room", "sill", 0.06), ("room", "doorframe", 0.06),
    # soft things give: paws press, people sink into seats, feet into the rug
    ("james", "cushion", 0.06), ("cushion", "sofa", 0.05), ("seat-*", "amara", 0.09), ("seat-*", "mei", 0.09),
    ("seat-*", "dev", 0.09), ("seat-*", "theo", 0.09), ("seat-*", "delgado", 0.09), ("rug", "*", 0.02),
    ("books*", "james", 0.02),  # asleep on the pile, belly over the top book
    # hands at work
    ("dev", "dough", 0.06), ("mei", "dough", 0.04), ("knife", "dough", 0.06), ("amara", "bowl", 0.03),
    ("theo", "pan", 0.03), ("counter@north", "theo", 0.035), ("amara", "bowl", 0.04), ("mei", "table", 0.03), ("dev", "table", 0.03),
    # flying up the stairs in shot 04, a toe brushes the top step for a frame
    ("dev", "stairs", 0.02),
    # the flat
    ("room", "bookshelf*", 0.02), ("sill", "window", 0.05), ("door", "room", 0.015), ("armchair", "theo", 0.09), ("sofa", "amara", 0.09), ("sofa", "mei", 0.09),
    ("sofa", "dev", 0.09), ("books@stool", "delgado", 0.09), ("cushion", "sofa", 0.06),
]


# slug (matches frames/ and book/captions.md), seconds, function
SHOTS = [
    ("01-a-flat-full-of-books", 6.0, shot_flat),
    ("03-the-quiet", 6.5, shot_quiet),   # plays before the doors, so James walks out to answer the knock
    ("02-the-doors", 6.5, shot_doors),
    ("04-the-guests-arrive", 6.5, shot_guests),
    ("05-the-rule", 7.0, shot_rule),
    ("06-making-biscuits", 9.5, shot_biscuits),
    ("07-two-and-a-quarter", 7.0, shot_plate),
    ("08-together", 7.5, shot_together),
    ("09-goodnight", 7.0, shot_goodnight),
    ("10-quiet-again", 8.0, shot_quiet_again),
]
