#!/usr/bin/env python3
"""Keep one region of an edited image and take everything else from the original.

    paste_region.py original.png edited.png out.png --box 375,570,665,795

An edit model asked to move a hand also nudges the face, the lines and the colours,
which flickers when the two stills become keyframes of one shot. Edit freely, then
paste back only the box (left,top,right,bottom, in the original's pixels): outside
it and its feathered edge the result is identical to the original. Needs Pillow.
"""
import argparse

from PIL import Image, ImageDraw, ImageFilter

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("original")
ap.add_argument("edited")
ap.add_argument("out")
ap.add_argument("--box", required=True, type=lambda s: tuple(int(v) for v in s.split(",")))
ap.add_argument("--feather", type=float, default=6)
a = ap.parse_args()

original = Image.open(a.original).convert("RGB")
edited = Image.open(a.edited).convert("RGB").resize(original.size, Image.LANCZOS)
mask = Image.new("L", original.size, 0)
ImageDraw.Draw(mask).rectangle(a.box, fill=255)
Image.composite(edited, original, mask.filter(ImageFilter.GaussianBlur(a.feather))).save(a.out)
