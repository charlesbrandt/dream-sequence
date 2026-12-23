#!/usr/bin/env python3
"""Draft floor plan of James's flat, top down and to scale -> ../renders/blockout/floorplan.png

The layout is in flat.py; this file adds furniture labels.
"""
from math import cos, sin, radians
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import flat as F

S = 128                                   # pixels per metre
X0, X1, Y0, Y1 = -5.4, 5.6, -6.0, 2.4     # area of one view
W, H, HEAD = int((X1 - X0) * S), int((Y1 - Y0) * S), 90

PAPER, INK, FLOOR, WOOD = "#f7f3e6", "#2b2622", "#ead9b8", "#8a5a3b"
BOOK, SOFT, GLASS, CAT = "#a4543f", "#b9706a", "#9cc3d5", "#e9a23b"


def font(size, bold=False):
    return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'-Bold' if bold else ''}.ttf", size)


class View:
    def __init__(self, image, left):
        self.d, self.left = ImageDraw.Draw(image), left

    def p(self, x, y):
        return (self.left + (x - X0) * S, HEAD + (Y1 - y) * S)

    def rect(self, x0, y0, x1, y1, fill=None, outline=INK, width=2):
        self.d.rectangle([self.p(x0, y1), self.p(x1, y0)], fill=fill, outline=outline, width=width)

    def turned(self, x, y, w, h, deg, fill):
        c, s = cos(radians(deg)), sin(radians(deg))
        pts = [self.p(x + a * c - b * s, y + a * s + b * c)
               for a, b in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
        self.d.polygon(pts, fill=fill, outline=INK)

    def dot(self, x, y, r, fill, outline=INK):
        cx, cy = self.p(x, y)
        self.d.ellipse([cx - r * S, cy - r * S, cx + r * S, cy + r * S], fill=fill, outline=outline, width=2)

    def text(self, x, y, s, size=17, color=INK, bold=False):
        self.d.multiline_text(self.p(x, y), s, font=font(size, bold), fill=color, anchor="mm", align="center")

    def wall(self, *a):
        self.d.line([self.p(a[0], a[1]), self.p(a[2], a[3])], fill=INK, width=11)

    def door(self, x0, y0, x1, y1, color=WOOD):
        self.d.line([self.p(x0, y0), self.p(x1, y1)], fill=color, width=8)


def plan(v):
    for r in F.FLOORS:
        v.rect(*r, fill=FLOOR, outline=None)
    for w in F.WALLS:
        v.wall(*w)
    v.rect(F.WINDOW[0], 1.86, F.WINDOW[1], 1.96, fill=GLASS)
    ny = F.BEDROOM[3]
    v.rect(F.BEDROOM_WINDOW[0], ny - 0.08, F.BEDROOM_WINDOW[1], ny + 0.02, fill=GLASS)

    # doors: the three that the film opens drawn open, the bedroom and bathroom ones shut
    hx, ky = F.HALL_DOOR[0], F.KITCHEN_DOOR[0]
    v.door(hx, -2.1, hx, -1.2)
    v.door(2.05, ky, 2.95, ky)
    v.door(F.FRONT_DOOR[0], -4.1, F.FRONT_DOOR[0], -3.2, "#d8d4cc")
    for x, (y0, y1) in ((F.HALL[0], F.BEDROOM_DOOR), (F.HALL[2], F.BATH_DOOR)):
        v.door(x, y0, x, y1)

    for i in range(1, 6):  # stairs
        v.d.line([v.p(-2.5, -5.0 - i * 0.17), v.p(0.2, -5.0 - i * 0.17)], fill=INK, width=2)

    for r in F.SHELVES + (F.BEDROOM_SHELF,):
        v.rect(*r, fill=BOOK)
    v.rect(*F.RADIATOR, fill="white")
    v.turned(F.ARMCHAIR[0], F.ARMCHAIR[1], 0.78, 0.74, F.ARMCHAIR[2], SOFT)
    x0, y0, x1, y1 = F.SOFA
    v.rect(x0, y0, x1, y1, fill=SOFT)
    v.rect(x1 - 0.18, y0, x1, y1, fill="#96554f")
    for x, y in F.STACKS:
        v.turned(x, y, 0.27, 0.20, 12, BOOK)
    v.turned(*F.JAMES_STACK, 0.40, 0.32, -8, BOOK)
    v.dot(*F.JAMES_STACK, 0.13, CAT)

    # bedroom and bathroom
    x0, y0, x1, y1 = F.BED
    v.rect(x0, y0, x1, y1, fill=SOFT)
    for py in (y0 + 0.12, (y0 + y1) / 2 + 0.06):
        v.rect(x0 + 0.08, py, x0 + 0.45, py + 0.52, fill="white")
    v.rect(*F.NIGHTSTAND, fill="#cfa877")
    v.rect(*F.WARDROBE, fill="#cfa877")
    for r in (F.TUB, F.TOILET, F.SINK):
        v.rect(*r, fill="white")

    # kitchen
    for r in F.COUNTERS:
        v.rect(*r, fill="#cfa877")
    v.rect(*F.TABLE, fill="#e3c89a")
    v.rect(*F.FRIDGE, fill="white")
    hx, hy = F.FRIDGE_HINGE                                             # the door's swing
    w = F.FRIDGE[3] - F.FRIDGE[1]
    cx, cy = v.p(hx, hy)
    v.d.arc([cx - w * S, cy - w * S, cx + w * S, cy + w * S], 180, 270, fill="#8d857a", width=2)
    v.d.line([v.p(hx, hy), v.p(hx - w, hy)], fill="#8d857a", width=2)

    v.text(-0.1, -0.9, "MAIN ROOM", 21, bold=True)
    v.text(2.9, -1.0, "KITCHEN", 21, bold=True)
    v.text(-3.6, -3.05, "BEDROOM", 21, bold=True)
    v.text(0.35, -3.2, "BATH", 18, bold=True)
    v.text(-1.25, -2.65, "hall", 18)
    v.text(-0.55, -4.55, "landing", 18)
    v.text(-2.05, -5.45, "stairs down", 16)
    v.text(0, 2.13, "window, radiator under it", 17)
    v.text(-3.55, -0.5, "window", 17)
    v.text(-3.9, -2.05, "bed", 17, "white")
    v.text(-2.95, -3.78, "wardrobe", 15)
    v.text(0.55, -3.7, "tub", 15)
    v.text(1.22, 0.92, "armchair", 15, "white")
    v.text(0.85, -0.8, "sofa", 16, "white")
    v.text(0.0, -0.17, "James", 16, bold=True)
    v.text(4.9, -0.6, "fridge", 15)
    v.text(3.55, -0.62, "table", 15)


image = Image.new("RGB", (W, HEAD + H), PAPER)
view = View(image, 0)
plan(view)
view.d.text((W / 2, 34), "James's flat", font=font(28, True), fill=INK, anchor="mm")
out = Path(__file__).resolve().parent.parent / "renders" / "blockout" / "floorplan.png"
out.parent.mkdir(parents=True, exist_ok=True)
image.save(out)
print(out)
