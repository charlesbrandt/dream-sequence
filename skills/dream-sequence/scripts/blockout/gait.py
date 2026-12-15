"""A cat's walk, driven by distance covered. Plain Python: Blender and the tests both import it.

x is forward, in metres from where the walk starts. A paw on the floor has one
fixed spot; only a lifted paw moves. The gait has its own clock (`phase`, in
strides) that runs one stride past the body's stop, so every paw gets set down.

Example to adapt: the constants are a house cat walking 0.76 m between 0.8 s and
5.9 s. It gives paw positions and weight cues; posing a rig with them is yours.

    p = phase(t)                    # seconds -> strides
    x = body(p)                     # metres the body has covered
    x, height, swing = paw("FL", p) # BL, FL, BR, FR; swing is None while the paw is down
"""
from math import cos, pi, sin

# Footfall order of a walk: back left, front left, back right, front right.
OFFSET = {"BL": 0.0, "FL": 0.25, "BR": 0.5, "FR": 0.75}
DUTY = 0.62          # share of each stride a paw spends on the floor
PEEL = 0.18          # last part of that, where the heel rolls up before the toes leave
LIFT = 0.022         # how high a paw swings; folding the paw adds clearance
DISTANCE = 0.76
STRIDES = 4          # while the body is moving
START, END = 0.8, 5.9  # seconds: first paw lifts, last paw is down
RAMP = 0.9           # strides spent getting up to speed, and again slowing down


def smooth(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def phase(t):
    """Strides since the start: eases in and out in time."""
    u = min(max((t - START) / (END - START), 0.0), 1.0)
    k = 0.16  # share of the time spent changing speed
    v = 1.0 / (1.0 - k)
    if u < k:
        p = v * u * u / (2 * k)
    elif u > 1 - k:
        p = 1.0 - v * (1 - u) ** 2 / (2 * k)
    else:
        p = v * (u - k / 2)
    return p * (STRIDES + 1)


def body(p):
    """Distance the body has covered at gait phase p: trapezoid speed over 0..STRIDES."""
    u = min(max(p, 0.0), STRIDES)
    v = DISTANCE / (STRIDES - RAMP)
    if u < RAMP:
        return v * u * u / (2 * RAMP)
    if u > STRIDES - RAMP:
        return DISTANCE - v * (STRIDES - u) ** 2 / (2 * RAMP)
    return v * (u - RAMP / 2)


def _cycle(key, p):
    """(footfall number, place in that stride 0..1, swing 0..1 or None when down)."""
    q = p - OFFSET[key]
    k = int(q // 1)
    u = q - k
    if u < DUTY:
        return k, u, None
    # A swing already under way when the walk begins is squeezed to start at 0,
    # so that the animal stands on four paws.
    begin, end = max(OFFSET[key] + k + DUTY, 0.0), OFFSET[key] + k + 1
    return k, u, min(max((p - begin) / (end - begin), 0.0), 1.0)


def _spot(key, n):
    """Where footfall n lands: under the body's position at mid-stance."""
    return body(n + OFFSET[key] + DUTY / 2)


def _size(key, k):
    """0 for a paw that is not going anywhere .. 1 for a full step."""
    return min((_spot(key, k + 1) - _spot(key, k)) / 0.10, 1.0)


def paw(key, p):
    """(forward distance of the paw, height, swing 0..1 or None when down)."""
    k, _, s = _cycle(key, p)
    a, b = _spot(key, k), _spot(key, k + 1)
    if s is None or b - a < 1e-4:
        return a, 0.0, None
    # no speed, forward or up, at the moment of leaving or landing
    return a + (b - a) * (0.5 - 0.5 * cos(pi * s)), LIFT * _size(key, k) * sin(pi * s ** 0.8) ** 2, s


def paw_shape(key, p):
    """(heel raised 0..1, toes curled 0..1, toes tipped up to land 0..1)."""
    k, u, s = _cycle(key, p)
    size = _size(key, k)
    if s is None:  # rolling up onto the toes
        heel = smooth((u - (DUTY - PEEL)) / PEEL) if OFFSET[key] + k + DUTY - PEEL >= 0 else 0.0
        return heel * size, 0.0, 0.0
    first = OFFSET[key] + k + DUTY - PEEL < 0  # no roll-off before the very first step
    heel = 0.0 if first else 1 - smooth(s / 0.55)
    curl = sin(pi * min(s / 0.85, 1.0)) ** 2
    reach = sin(pi * min(max((s - 0.6) / 0.4, 0.0), 1.0)) ** 2
    return heel * size, curl * size, reach * size


def carry(key, p):
    """+1 as the leg takes the weight at mid-stance, -1 opposite: lifts its shoulder or hip."""
    return cos(2 * pi * (p - OFFSET[key] - DUTY / 2))


def support(p, keys):
    """-1..1 rise and fall of a pair of legs: highest over a planted leg, lowest as weight passes."""
    a = OFFSET[keys[0]] + DUTY / 2
    return cos(4 * pi * (p - a))


def sway(p, keys):
    """-1..1 side to side: toward whichever of the pair is carrying."""
    return cos(2 * pi * (p - OFFSET[keys[0]] - DUTY / 2))


def energy(t):
    """0 standing still .. 1 at full walking speed."""
    a, b = body(phase(t - 0.06)), body(phase(t + 0.06))
    return min((b - a) / 0.12 / (DISTANCE / 3.9), 1.0)
