#!/usr/bin/env python3
"""Generate SlideX brand images (banner, social preview) and framed screenshots.

Usage:
    python3 build/make_branding.py
    python3 build/make_branding.py --desktop shot.png --phone phone.png

The banner and social preview are deterministic: same input, same output, no
network access. Screenshots are optional; when supplied they are rounded,
bordered and given a soft shadow, then written to assets/.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_icon import build_icon  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"

FONT_BOLD = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
FONT_REGULAR = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"

BG_TOP = (13, 17, 23)
BG_BOTTOM = (4, 6, 9)
TEXT = (242, 245, 248)
MUTED = (139, 151, 165)
ACCENT = (255, 59, 48)
ACCENT_DIM = (120, 22, 18)
BORDER = (42, 51, 61)


def _vertical_gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    pixels = image.load()
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(width):
            pixels[x, y] = color
    return image


def _glow(layer: Image.Image, center: tuple[int, int], radius: int, color: tuple[int, int, int], strength: int) -> None:
    """Paint an additive-looking radial glow onto an RGBA layer."""
    x0 = max(0, center[0] - radius)
    y0 = max(0, center[1] - radius)
    x1 = min(layer.width, center[0] + radius)
    y1 = min(layer.height, center[1] + radius)
    if x1 <= x0 or y1 <= y0:
        return
    glow = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    pixels = glow.load()
    cx, cy = center[0] - x0, center[1] - y0
    for y in range(glow.height):
        for x in range(glow.width):
            distance = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 / radius
            if distance >= 1.0:
                continue
            alpha = int(strength * (1.0 - distance) ** 2.4)
            if alpha:
                pixels[x, y] = (*color, alpha)
    layer.alpha_composite(glow, (x0, y0))


def _icon(size: int) -> Image.Image:
    return build_icon(1024).resize((size, size), Image.Resampling.LANCZOS)


def _chip(draw: ImageDraw.ImageDraw, x: int, y: int, label: str, font: ImageFont.FreeTypeFont) -> int:
    pad_x, pad_y = 16, 8
    bbox = draw.textbbox((0, 0), label, font=font)
    width = bbox[2] - bbox[0] + pad_x * 2
    height = bbox[3] - bbox[1] + pad_y * 2
    draw.rounded_rectangle(
        (x, y, x + width, y + height),
        radius=height // 2,
        fill=(19, 24, 31, 255),
        outline=(*BORDER, 255),
        width=1,
    )
    draw.text((x + pad_x, y + pad_y - 1), label, font=font, fill=MUTED)
    return width


def build_banner() -> Image.Image:
    width, height = 1280, 400
    image = _vertical_gradient((width, height), BG_TOP, BG_BOTTOM).convert("RGBA")
    _glow(image, (1160, 210), 260, ACCENT_DIM, 120)
    _glow(image, (1160, 210), 110, ACCENT, 90)

    draw = ImageDraw.Draw(image)
    # Thin top edge catches the light like a glass panel.
    draw.rectangle((0, 0, width, 1), fill=(255, 255, 255, 26))
    # Soft laser beam fading into the dot.
    beam = Image.new("RGBA", (250, 3), (0, 0, 0, 0))
    beam_pixels = beam.load()
    for x in range(beam.width):
        alpha = int(55 * (x / (beam.width - 1)) ** 2.2)
        for y in range(beam.height):
            beam_pixels[x, y] = (*ACCENT, alpha)
    image.alpha_composite(beam, (902, 203))
    draw.ellipse((1146, 192, 1170, 216), fill=(*ACCENT_DIM, 255))
    draw.ellipse((1152, 198, 1164, 210), fill=(*ACCENT, 255))
    draw.ellipse((1156, 202, 1160, 206), fill=(255, 190, 184, 255))

    icon = _icon(208)
    image.alpha_composite(icon, (72, 96))

    bold = lambda size: ImageFont.truetype(FONT_BOLD, size)  # noqa: E731
    regular = lambda size: ImageFont.truetype(FONT_REGULAR, size)  # noqa: E731

    word_font = bold(118)
    draw.text((320, 78), "Slide", font=word_font, fill=TEXT)
    slide_width = draw.textlength("Slide", font=word_font)
    draw.text((320 + slide_width, 78), "X", font=word_font, fill=ACCENT)

    draw.text(
        (326, 222),
        "Your phone is the remote. Your wrist is the laser.",
        font=regular(32),
        fill=MUTED,
    )

    chip_font = regular(22)
    x = 326
    for label in ("Windows", "Linux", "Android", "100 % local"):
        x += _chip(draw, x, 286, label, chip_font) + 12

    version_font = bold(22)
    version = "v1.0.1"
    v_width = draw.textlength(version, font=version_font)
    draw.rounded_rectangle((width - 56 - v_width - 28, 40, width - 56, 82), radius=21, outline=(*BORDER, 255), width=1)
    draw.text((width - 56 - v_width - 14, 48), version, font=version_font, fill=MUTED)
    return image


def build_social() -> Image.Image:
    width, height = 1280, 640
    image = _vertical_gradient((width, height), BG_TOP, BG_BOTTOM).convert("RGBA")
    _glow(image, (1100, 120), 340, ACCENT_DIM, 110)
    _glow(image, (180, 560), 260, (30, 60, 90), 80)

    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, width, 1), fill=(255, 255, 255, 26))

    icon = _icon(176)
    image.alpha_composite(icon, ((width - 176) // 2, 88))

    bold = lambda size: ImageFont.truetype(FONT_BOLD, size)  # noqa: E731
    regular = lambda size: ImageFont.truetype(FONT_REGULAR, size)  # noqa: E731

    title_font = bold(132)
    title = "SlideX"
    title_width = draw.textlength(title, font=title_font)
    draw.text(((width - title_width) / 2, 288), "Slide", font=title_font, fill=TEXT)
    draw.text(
        ((width - title_width) / 2 + draw.textlength("Slide", font=title_font), 288),
        "X",
        font=title_font,
        fill=ACCENT,
    )

    tagline = "Presentation remote + gyroscope laser for Windows, Linux and Android"
    tagline_font = regular(30)
    draw.text(((width - draw.textlength(tagline, font=tagline_font)) / 2, 462), tagline, font=tagline_font, fill=MUTED)

    chip_font = regular(22)
    labels = ("Windows", "Linux", "Android", "Open source · MIT")
    widths = [draw.textlength(label, font=chip_font) + 32 for label in labels]
    x = (width - (sum(widths) + 12 * (len(labels) - 1))) / 2
    for label, chip_width in zip(labels, widths):
        _chip(draw, int(x), 520, label, chip_font)
        x += chip_width + 12

    url_font = regular(22)
    url = "github.com/byte-sajid/SlideX"
    draw.text(((width - draw.textlength(url, font=url_font)) / 2, 578), url, font=url_font, fill=(96, 108, 122))
    return image


def _framed(source: Path, radius: int, shadow_blur: int = 26) -> Image.Image:
    shot = Image.open(source).convert("RGBA")
    mask = Image.new("L", shot.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, shot.width - 1, shot.height - 1), radius=radius, fill=255)
    shot.putalpha(mask)

    padding = shadow_blur * 3
    canvas = Image.new("RGBA", (shot.width + padding * 2, shot.height + padding * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 110), (padding, padding + shadow_blur // 2), mask)
    shadow = shadow.filter(ImageFilter.GaussianBlur(shadow_blur))
    canvas.alpha_composite(shadow)
    canvas.alpha_composite(shot, (padding, padding))

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        (padding, padding, padding + shot.width - 1, padding + shot.height - 1),
        radius=radius,
        outline=(*BORDER, 255),
        width=2,
    )
    return canvas


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate SlideX branding images")
    parser.add_argument("--desktop", type=Path, help="raw desktop screenshot to frame")
    parser.add_argument("--phone", type=Path, help="raw phone screenshot to frame")
    args = parser.parse_args()

    ASSETS.mkdir(parents=True, exist_ok=True)

    banner = build_banner()
    banner.save(ASSETS / "banner.png", optimize=True)
    print("wrote assets/banner.png (1280x400)")

    social = build_social()
    social.save(ASSETS / "social-preview.png", optimize=True)
    print("wrote assets/social-preview.png (1280x640)")

    if args.desktop:
        framed = _framed(args.desktop, radius=18)
        framed.save(ASSETS / "screenshot-desktop.png", optimize=True)
        print(f"wrote assets/screenshot-desktop.png ({framed.width}x{framed.height})")

    if args.phone:
        framed = _framed(args.phone, radius=48, shadow_blur=30)
        # Phone screenshots are tall; keep the README readable at ~42 % width.
        framed = framed.resize((round(framed.width * 0.46), round(framed.height * 0.46)), Image.Resampling.LANCZOS)
        framed.save(ASSETS / "screenshot-phone.png", optimize=True)
        print(f"wrote assets/screenshot-phone.png ({framed.width}x{framed.height})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
