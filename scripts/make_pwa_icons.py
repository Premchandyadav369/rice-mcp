#!/usr/bin/env python3
"""Generate the farmer-page (PWA) icons. Standard library only; no runtime dependency.

    python scripts/make_pwa_icons.py

Writes into src/rice_mcp/static/ (shipped in the wheel, served at /icons/<name>):
  icon-192.png, icon-512.png   purpose "any": rounded green tile with a white seedling
  icon-maskable-512.png        purpose "maskable": full-bleed green, seedling inside the
                               central safe zone (Android crops maskable icons to a circle)
  apple-touch-icon.png         180 px, full-bleed (iOS rounds the corners itself)

The PNGs are committed. Re-run this only to change the artwork; output is deterministic.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "rice_mcp" / "static"
GREEN = (22, 101, 52)  # #166534, the page theme colour
WHITE = (255, 255, 255)
SUPERSAMPLE = 3


def _in_ellipse(u: float, v: float, cx: float, cy: float, a: float, b: float, deg: float) -> bool:
    t = math.radians(deg)
    du, dv = u - cx, v - cy
    x = du * math.cos(t) + dv * math.sin(t)
    y = -du * math.sin(t) + dv * math.cos(t)
    return (x / a) ** 2 + (y / b) ** 2 <= 1.0


def _in_seedling(u: float, v: float) -> bool:
    """White artwork in a unit box: u right, v up, both in [-1, 1]."""
    stem = abs(u) <= 0.05 and -0.52 <= v <= 0.12
    soil = abs(v + 0.56) <= 0.05 and abs(u) <= 0.42
    left_leaf = _in_ellipse(u, v, -0.25, 0.26, 0.31, 0.13, -32)
    right_leaf = _in_ellipse(u, v, 0.25, 0.26, 0.31, 0.13, 32)
    return stem or soil or left_leaf or right_leaf


def _in_rounded_square(u: float, v: float, half: float, radius: float) -> bool:
    du, dv = abs(u) - (half - radius), abs(v) - (half - radius)
    if du <= 0 or dv <= 0:
        return abs(u) <= half and abs(v) <= half
    return du * du + dv * dv <= radius * radius


def render(size: int, full_bleed: bool, art_scale: float) -> bytes:
    """Return RGBA pixel rows (with PNG filter bytes) for one icon."""
    n = SUPERSAMPLE
    rows = bytearray()
    for py in range(size):
        rows.append(0)  # PNG filter type 0 (none)
        for px in range(size):
            bg_hits = fg_hits = 0
            for sy in range(n):
                for sx in range(n):
                    u = ((px + (sx + 0.5) / n) / size) * 2 - 1
                    v = 1 - ((py + (sy + 0.5) / n) / size) * 2
                    if full_bleed or _in_rounded_square(u, v, 1.0, 0.36):
                        bg_hits += 1
                        if _in_seedling(u / art_scale, v / art_scale):
                            fg_hits += 1
            total = n * n
            alpha = round(255 * bg_hits / total)
            if bg_hits:
                mix = fg_hits / bg_hits
                rgb = tuple(round(GREEN[i] * (1 - mix) + WHITE[i] * mix) for i in range(3))
            else:
                rgb = GREEN
            rows.extend((*rgb, alpha))
    return bytes(rows)


def png_bytes(size: int, raw_rows: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_rows, 9))
        + chunk(b"IEND", b"")
    )


ICONS = [
    # name, size, full_bleed, art_scale
    ("icon-192.png", 192, False, 0.95),
    ("icon-512.png", 512, False, 0.95),
    ("icon-maskable-512.png", 512, True, 0.78),  # artwork inside the 80% safe circle
    ("apple-touch-icon.png", 180, True, 0.85),
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, size, full_bleed, art_scale in ICONS:
        data = png_bytes(size, render(size, full_bleed, art_scale))
        (OUT_DIR / name).write_bytes(data)
        print(f"wrote {OUT_DIR / name} ({size}x{size}, {len(data)} bytes)")


if __name__ == "__main__":
    main()
