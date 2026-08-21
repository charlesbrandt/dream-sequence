"""Deterministic pass/fail for a portal frame's masked region.

Crops ``portal.mask`` from a rendered PNG and compares its dominant color
against every named ``config.yaml`` palette entry (``frames.load_palette``).
Pass if the closest match is ``portal.palette``; fail otherwise. Pixel math
only, no model call -- the same instinct as folk's "no LLM in the rebuild
path," applied here to a pass/fail gate that has to run unattended after
every portal render rather than a data pipeline. See
docs/design/portal-frames.md.

Stdlib-only PNG decoder (same posture as ``imgsize.py``'s header-only read):
handles the one shape every render in this workspace has actually produced --
8-bit, non-interlaced, color type 2 (RGB) or 6 (RGBA). Anything else raises
rather than silently reading garbage.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

Rgb = tuple[int, int, int]


class UnsupportedPng(ValueError):
    """A PNG shape this decoder doesn't handle -- fail loud, not silently wrong."""


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def decode_rgb(path: Path) -> tuple[int, int, bytes]:
    """(width, height, rgb_bytes) -- 3 bytes per pixel, row-major, no padding."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise UnsupportedPng(f"{path}: not a PNG")

    width = height = bit_depth = color_type = interlace = None
    idat = bytearray()
    pos = 8
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = \
                struct.unpack(">IIBBBBB", payload)
        elif kind == b"IDAT":
            idat.extend(payload)
        elif kind == b"IEND":
            break
        pos += 12 + length

    if width is None:
        raise UnsupportedPng(f"{path}: no IHDR chunk")
    if bit_depth != 8 or interlace != 0 or color_type not in (2, 6):
        raise UnsupportedPng(
            f"{path}: unsupported PNG shape (bit_depth={bit_depth}, "
            f"color_type={color_type}, interlace={interlace}) -- expected 8-bit, "
            "non-interlaced RGB or RGBA, which is what every render in this "
            "workspace has produced so far")

    channels = 3 if color_type == 2 else 4
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    out = bytearray(width * height * 3)
    prev = bytearray(stride)
    src = 0
    for y in range(height):
        filter_type = raw[src]
        src += 1
        row = bytearray(raw[src:src + stride])
        src += stride
        for x in range(stride):
            a = row[x - channels] if x >= channels else 0
            b = prev[x]
            c = prev[x - channels] if x >= channels else 0
            if filter_type == 1:
                row[x] = (row[x] + a) & 0xFF
            elif filter_type == 2:
                row[x] = (row[x] + b) & 0xFF
            elif filter_type == 3:
                row[x] = (row[x] + (a + b) // 2) & 0xFF
            elif filter_type == 4:
                row[x] = (row[x] + _paeth(a, b, c)) & 0xFF
        dest = y * width * 3
        if channels == 3:
            out[dest:dest + stride] = row
        else:
            for x in range(width):
                out[dest + x * 3:dest + x * 3 + 3] = row[x * 4:x * 4 + 3]
        prev = row
    return width, height, bytes(out)


def crop_rgb(width: int, height: int, rgb: bytes, box: list[int]) -> bytes:
    x0, y0, x1, y1 = box
    x0, x1 = max(0, min(x0, x1, width)), min(width, max(x0, x1))
    y0, y1 = max(0, min(y0, y1, height)), min(height, max(y0, y1))
    out = bytearray()
    for y in range(y0, y1):
        start = (y * width + x0) * 3
        end = (y * width + x1) * 3
        out.extend(rgb[start:end])
    return bytes(out)


def dominant_color(rgb: bytes, bucket: int = 16) -> Rgb:
    """The most common coarse color bucket's mean.

    A plain average would let a thin bright edge or a small figure inside the
    mask (see portal-frames.md's open question on cast overlap) skew the
    result away from what actually fills the region; bucketing first and
    taking the largest bucket's mean is still pixel math, just more robust to
    an outlier.
    """
    if not rgb:
        raise ValueError("empty region -- portal.mask crops to nothing")
    counts: dict[tuple[int, int, int], list[int]] = {}
    for i in range(0, len(rgb), 3):
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        key = (r // bucket, g // bucket, b // bucket)
        entry = counts.setdefault(key, [0, 0, 0, 0])
        entry[0] += r
        entry[1] += g
        entry[2] += b
        entry[3] += 1
    _, (rs, gs, bs, n) = max(counts.items(), key=lambda kv: kv[1][3])
    return (rs // n, gs // n, bs // n)


def hex_to_rgb(hex_str: str) -> Rgb:
    h = hex_str.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def rgb_to_hex(rgb: Rgb) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def nearest_entry(rgb: Rgb, palette: list[dict]) -> dict | None:
    """The closest named ``config.yaml`` palette entry to *rgb*, or None if
    the palette has no named entries at all (nothing to compare against)."""
    named = [e for e in palette if e.get("name") and e.get("hex")]
    if not named:
        return None

    def dist2(entry: dict) -> int:
        er, eg, eb = hex_to_rgb(entry["hex"])
        return (er - rgb[0]) ** 2 + (eg - rgb[1]) ** 2 + (eb - rgb[2]) ** 2

    return min(named, key=dist2)


@dataclass
class RegionResult:
    name: str        # "" for a flat (non-``regions:``) portal block
    dominant: Rgb
    nearest: str      # nearest palette entry's name, "" if the palette has none
    expected: str      # this region's declared palette entry name
    passed: bool


@dataclass
class Result:
    regions: list[RegionResult]
    passed: bool    # all(r.passed for r in regions) -- one failing sub-region fails the whole check


def _check_region(width: int, height: int, rgb: bytes, mask: list[int], name: str,
                   expected: str, palette: list[dict]) -> RegionResult:
    region = crop_rgb(width, height, rgb, mask)
    dominant = dominant_color(region)
    entry = nearest_entry(dominant, palette)
    nearest_name = entry["name"] if entry else ""
    return RegionResult(name=name, dominant=dominant, nearest=nearest_name, expected=expected,
                        passed=bool(nearest_name) and nearest_name == expected)


def check(image_path: Path, portal: dict, palette: list[dict]) -> Result:
    """Run the check for one rendered image against one frame's ``portal:`` block.

    A flat ``portal.palette`` block checks as one region (name ``""``); a
    ``portal.regions`` block checks each declared sub-region independently and
    fails the whole check if any one of them does -- averaging ground and sky
    into a single dominant color is exactly what let a failing half hide
    behind a passing one (or vice versa) before ``regions:`` existed. See
    docs/design/portal-frames.md.
    """
    width, height, rgb = decode_rgb(image_path)
    if "regions" in portal:
        results = [_check_region(width, height, rgb, r["mask"], r["name"], r["palette"], palette)
                   for r in portal["regions"]]
    else:
        results = [_check_region(width, height, rgb, portal["mask"], "", portal["palette"], palette)]
    return Result(regions=results, passed=all(r.passed for r in results))
