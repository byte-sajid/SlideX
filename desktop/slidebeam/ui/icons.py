"""Runtime icon generation and asset lookup (works from source and PyInstaller)."""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPixmap, QRadialGradient


def asset_dir() -> Path:
    """Directory containing packaged assets (slides into PyInstaller's _MEIPASS)."""
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen) / "slidebeam" / "assets"
    return Path(__file__).resolve().parent.parent / "assets"


def draw_laser_icon(size: int = 256) -> QPixmap:
    """A dark rounded tile with a glowing red laser dot."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    radius = size * 0.22
    tile = QRectF(size * 0.04, size * 0.04, size * 0.92, size * 0.92)
    gradient = QLinearGradient(tile.topLeft(), tile.bottomRight())
    gradient.setColorAt(0.0, QColor("#1B2129"))
    gradient.setColorAt(1.0, QColor("#0A0D11"))
    painter.setBrush(QBrush(gradient))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(tile, radius, radius)

    center = QPointF(size / 2, size / 2)
    glow_radius = size * 0.34
    glow = QRadialGradient(center, glow_radius)
    glow.setColorAt(0.0, QColor(255, 90, 70, 210))
    glow.setColorAt(0.45, QColor(255, 42, 42, 90))
    glow.setColorAt(1.0, QColor(255, 42, 42, 0))
    painter.setBrush(QBrush(glow))
    painter.drawEllipse(center, glow_radius, glow_radius)

    core_radius = size * 0.10
    core = QRadialGradient(center, core_radius)
    core.setColorAt(0.0, QColor("#FFFFFF"))
    core.setColorAt(0.55, QColor("#FF5A46"))
    core.setColorAt(1.0, QColor("#FF2A2A"))
    painter.setBrush(QBrush(core))
    painter.drawEllipse(center, core_radius, core_radius)
    painter.end()
    return pixmap


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    """Prefer the packaged PNG/ICO, otherwise draw one on the fly."""
    for name in ("slidebeam.png", "slidebeam.ico"):
        candidate = asset_dir() / name
        if candidate.exists():
            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon
    icon = QIcon()
    for px in (16, 32, 64, 128, 256):
        icon.addPixmap(draw_laser_icon(px))
    return icon
