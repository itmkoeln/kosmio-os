#!/usr/bin/env python3
"""
Procedural Colorful PNG Generator for Kosmio OS Plymouth Bootscreen.
- Generates crisp horizontal gradient progress-bar PNGs (bar-bg.png, bar-fg.png)
- Generates a colorful geometric cosmic emblem PNG if an Esperanto animal
  codename does not yet have a custom hand-crafted illustration.

Uses pure Python (zlib + struct) with zero third-party dependencies so it works
in minimal initramfs/Docker/Archiso environments!
"""

from __future__ import annotations

import hashlib
import math
import struct
import zlib
from pathlib import Path


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    c = hex_color.strip().lstrip("#")
    if len(c) != 6:
        return (0, 229, 255)
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def write_rgba_png(path: Path, width: int, height: int, rgba_rows: list[bytes]) -> None:
    def chunk(chunk_type: bytes, data: bytes) -> bytes:
        body = chunk_type + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + row for row in rgba_rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def generate_bar_assets(theme_dir: Path, primary_hex: str, secondary_hex: str) -> None:
    """Generates bar-bg.png and colorful gradient bar-fg.png for Plymouth."""
    w, h = 420, 8
    r1, g1, b1 = hex_to_rgb(primary_hex)
    r2, g2, b2 = hex_to_rgb(secondary_hex)

    bg_row = bytes([32, 38, 52, 220] * w)
    write_rgba_png(theme_dir / "bar-bg.png", w, h, [bg_row] * h)

    fg_pixels = bytearray()
    for x in range(w):
        t = x / max(1, w - 1)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        fg_pixels.extend((r, g, b, 255))
    fg_row = bytes(fg_pixels)
    write_rgba_png(theme_dir / "bar-fg.png", w, h, [fg_row] * h)


def generate_procedural_animal_emblem(
    out_path: Path,
    codename: str,
    primary_hex: str,
    secondary_hex: str,
    size: int = 256,
) -> None:
    """Generates a colorful, deterministic geometric mandala/totem PNG for any new animal codename."""
    r1, g1, b1 = hex_to_rgb(primary_hex)
    r2, g2, b2 = hex_to_rgb(secondary_hex)
    seed = int(hashlib.sha256(codename.encode("utf-8")).hexdigest()[:8], 16)
    petals = 5 + (seed % 5)
    cx = cy = size / 2.0
    max_r = size * 0.44

    rows: list[bytes] = []
    for y in range(size):
        row = bytearray()
        dy = y - cy
        for x in range(size):
            dx = x - cx
            dist = math.hypot(dx, dy)
            angle = math.atan2(dy, dx)
            norm_r = dist / max_r

            if norm_r > 1.05:
                row.extend((0, 0, 0, 255))
                continue

            wave = 0.72 + 0.24 * math.cos(petals * angle + (seed % 7))
            ring = math.exp(-((norm_r - wave) ** 2) * 42.0)
            core = math.exp(-((norm_r) ** 2) * 7.5)
            halo = math.exp(-((norm_r - 0.94) ** 2) * 160.0) * 0.75
            intensity = min(1.0, ring * 0.95 + core * 0.85 + halo)

            mix = 0.5 + 0.5 * math.sin(angle * 2.0 + norm_r * 3.0)
            r = int((r1 * (1 - mix) + r2 * mix) * intensity)
            g = int((g1 * (1 - mix) + g2 * mix) * intensity)
            b = int((b1 * (1 - mix) + b2 * mix) * intensity)
            row.extend((r, g, b, 255))
        rows.append(bytes(row))

    write_rgba_png(out_path, size, size, rows)


if __name__ == "__main__":
    import sys

    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        print("Usage: generate_fallback_animal.py <out.png> <codename> <primary_hex> <secondary_hex>")
        raise SystemExit(0)
    if len(sys.argv) < 5:
        print("Usage: generate_fallback_animal.py <out.png> <codename> <primary_hex> <secondary_hex>", file=sys.stderr)
        raise SystemExit(2)
    generate_procedural_animal_emblem(Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4])
    print(f"Generated {sys.argv[1]}")
