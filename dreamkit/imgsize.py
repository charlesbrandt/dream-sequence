"""Pixel dimensions of a PNG or JPEG, read from its header only -- no Pillow.

The toolkit is stdlib-only throughout (see ``comfy.py``'s hand-rolled
multipart upload for the same reasoning); this is the one place pixel
dimensions are needed, and a reference photo's own header already has them
without decoding a single pixel.
"""

from __future__ import annotations

import struct
from pathlib import Path

# JPEG SOF (start-of-frame) markers that carry a width/height payload. Other
# 0xC-range markers (0xC4 DHT, 0xC8 JPG reserved, 0xCC DAC) are excluded --
# they don't encode dimensions the same way.
_JPEG_SOF_MARKERS = frozenset({
    0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
})


def pixel_size(path: Path) -> tuple[int, int] | None:
    """(width, height), or None if *path* is missing, unreadable, or neither
    PNG nor JPEG.

    A soft failure by design -- callers fall back rather than refuse when a
    reference photo's dimensions can't be read, same posture as every other
    capability check in this toolkit.
    """
    try:
        with path.open("rb") as f:
            head = f.read(24)
            if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) == 24:
                width, height = struct.unpack(">II", head[16:24])
                return width, height
            if head[:2] == b"\xff\xd8":
                return _jpeg_size(f)
    except OSError:
        return None
    return None


def _jpeg_size(f) -> tuple[int, int] | None:
    """Scan JPEG markers from just after SOI for the first SOF segment."""
    f.seek(2)
    while True:
        marker = f.read(2)
        if len(marker) < 2 or marker[0] != 0xFF:
            return None
        kind = marker[1]
        if kind == 0xD9:  # EOI -- ran out of markers without finding a SOF
            return None
        if kind == 0x01 or 0xD0 <= kind <= 0xD7:  # TEM / RSTn -- no payload
            continue
        length_bytes = f.read(2)
        if len(length_bytes) < 2:
            return None
        length = struct.unpack(">H", length_bytes)[0]
        if kind in _JPEG_SOF_MARKERS:
            payload = f.read(5)  # 1 byte precision + 2 height + 2 width
            if len(payload) < 5:
                return None
            height, width = struct.unpack(">HH", payload[1:5])
            return width, height
        f.seek(length - 2, 1)
