#!/usr/bin/env python3
"""Generate the SlideX icon deterministically (no external assets needed).

Outputs:
  desktop/slidex/assets/slidex.png    256x256  (runtime window icon)
  desktop/slidex/assets/slidex.ico    16..256  (Windows exe / Inno Setup)
  desktop/slidex/assets/slidex.icns   128..1024 (macOS .app bundle)
  assets/slidex.png                   512x512  (README / store listing)
  android/app/src/main/res/mipmap-*/ic_launcher.png  (legacy launchers)

Run: python3 build/make_icon.py
"""

from __future__ import annotations

import io
import math
import struct
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]

BG_TOP = (18, 24, 31)
BG_BOTTOM = (5, 7, 10)
BORDER = (42, 49, 56)
ACCENT = (255, 59, 48)
ACCENT_DIM = (170, 32, 26)
FRAME = (232, 237, 242)
CANVAS = 1024


def _rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def _vertical_gradient(size: int, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    image = Image.new("RGB", (size, size))
    pixels = image.load()
    for y in range(size):
        t = y / max(1, size - 1)
        color = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(size):
            pixels[x, y] = color
    return image


def _glow(size: int, center: tuple[float, float], radius: float, color: tuple[int, int, int]) -> Image.Image:
    """Soft radial glow: additive-looking alpha falloff with a smooth curve."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pixels = layer.load()
    cx, cy = center
    for y in range(max(0, int(cy - radius)), min(size, int(cy + radius) + 1)):
        for x in range(max(0, int(cx - radius)), min(size, int(cx + radius) + 1)):
            distance = math.hypot(x - cx, y - cy) / radius
            if distance >= 1.0:
                continue
            alpha = int(150 * (1.0 - distance) ** 2.2)
            if alpha > 0:
                pixels[x, y] = (*color, alpha)
    return layer


def build_icon(size: int = CANVAS) -> Image.Image:
    scale = size / CANVAS
    radius = round(196 * scale)

    tile = _vertical_gradient(size, BG_TOP, BG_BOTTOM).convert("RGBA")
    tile.putalpha(_rounded_mask(size, radius))

    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle(
        (2, 2, size - 3, size - 3),
        radius=radius,
        outline=(*BORDER, 255),
        width=max(1, round(6 * scale)),
    )

    # Slide frame: a wide rounded rectangle with a laser dot in the middle.
    cx, cy = size / 2, size / 2
    frame_w, frame_h = 520 * scale, 330 * scale
    frame_box = (cx - frame_w / 2, cy - frame_h / 2, cx + frame_w / 2, cy + frame_h / 2)
    draw.rounded_rectangle(
        frame_box,
        radius=round(44 * scale),
        outline=(*FRAME, 235),
        width=max(2, round(16 * scale)),
    )

    # Two content lines inside the frame, kept away from the dot.
    line_color = (*BORDER, 255)
    line_w = max(2, round(14 * scale))
    for offset in (-78, 0, 78):
        y = cy + offset * scale
        draw.rounded_rectangle(
            (frame_box[0] + 58 * scale, y - line_w / 2, frame_box[0] + 58 * scale + 120 * scale, y + line_w / 2),
            radius=line_w // 2,
            fill=line_color,
        )

    # Laser glow + core, centred on the slide.
    tile.alpha_composite(_glow(size, (cx, cy), 230 * scale, ACCENT_DIM))
    tile.alpha_composite(_glow(size, (cx, cy), 120 * scale, ACCENT))
    dot = round(84 * scale)
    draw = ImageDraw.Draw(tile)
    draw.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=(*ACCENT, 255))
    core = round(38 * scale)
    draw.ellipse((cx - core, cy - core, cx + core, cy + core), fill=(255, 132, 122, 255))
    return tile


# PNG payloads are valid inside .icns containers since macOS 10.7, so the
# bundle icon can be produced on any platform without shelling out to iconutil.
ICNS_ENTRIES = (
    ("icp4", 16),
    ("icp5", 32),
    ("ic07", 128),
    ("ic08", 256),
    ("ic09", 512),
    ("ic10", 1024),
)


def _png_payload(icon: Image.Image, size: int) -> bytes:
    buffer = io.BytesIO()
    icon.resize((size, size), Image.Resampling.LANCZOS).save(buffer, format="PNG")
    return buffer.getvalue()


def write_icns(icon: Image.Image, path: Path) -> None:
    body = bytearray()
    for kind, size in ICNS_ENTRIES:
        payload = _png_payload(icon, size)
        body += kind.encode("ascii") + struct.pack(">I", len(payload) + 8) + payload
    path.write_bytes(b"icns" + struct.pack(">I", len(body) + 8) + bytes(body))


def main() -> int:
    icon = build_icon(CANVAS)
    outputs = [
        (ROOT / "desktop/slidex/assets/slidex.png", 256),
        (ROOT / "assets/slidex.png", 512),
    ]
    for path, size in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
        icon.resize((size, size), Image.Resampling.LANCZOS).save(path)
        print(f"wrote {path.relative_to(ROOT)} ({size}x{size})")

    ico_path = ROOT / "desktop/slidex/assets/slidex.ico"
    sizes = [16, 24, 32, 48, 64, 128, 256]
    icon.resize((256, 256), Image.Resampling.LANCZOS).save(
        ico_path, format="ICO", sizes=[(s, s) for s in sizes]
    )
    print(f"wrote {ico_path.relative_to(ROOT)} (16-256)")

    icns_path = ROOT / "desktop/slidex/assets/slidex.icns"
    write_icns(icon, icns_path)
    print(f"wrote {icns_path.relative_to(ROOT)} (128-1024)")

    # Legacy launcher mipmaps (adaptive icon covers API 26+, these are for
    # launchers/Pixel-style masks that still read the raster icon).
    for folder, px in (
        ("mipmap-mdpi", 48),
        ("mipmap-hdpi", 72),
        ("mipmap-xhdpi", 96),
        ("mipmap-xxhdpi", 144),
        ("mipmap-xxxhdpi", 192),
    ):
        target = ROOT / "android/app/src/main/res" / folder / "ic_launcher.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        icon.resize((px, px), Image.Resampling.LANCZOS).save(target)
        print(f"wrote {target.relative_to(ROOT)} ({px}x{px})")

    return 0


if __name__ == "__main__":
    sys.exit(main())
