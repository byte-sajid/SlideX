"""QR code rendering for the pairing window."""

from __future__ import annotations

import logging
from pathlib import Path

import qrcode
from PIL import Image
from PyQt6.QtGui import QImage, QPixmap

log = logging.getLogger(__name__)

DEFAULT_SIZE = 320


def _qr_image(uri: str, size: int) -> Image.Image:
    """Render a QR with a 4-module quiet zone, scaled with nearest-neighbour."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=4,
    )
    qr.add_data(uri)
    qr.make(fit=True)
    image = qr.make_image(fill_color="#000000", back_color="#FFFFFF").convert("RGB")
    total_modules = qr.modules_count + 2 * qr.border
    box = max(1, size // max(1, total_modules))
    target = box * total_modules
    # Resize only by whole pixels per module: uneven modules hurt real scanners.
    if image.width != target:
        image = image.resize((target, target), Image.Resampling.NEAREST)
    return image


def make_qr_pixmap(uri: str, size: int = DEFAULT_SIZE) -> QPixmap:
    """Return a crisp QPixmap for ``uri`` (white background for scannability)."""
    image = _qr_image(uri, size)
    data = image.tobytes("raw", "RGB")
    qimage = QImage(data, image.width, image.height, image.width * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(qimage.copy())


def save_qr_png(uri: str, path: Path | str, size: int = 640) -> Path:
    """Write the pairing QR to ``path`` (used by the export button and CI)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    _qr_image(uri, size).save(target, format="PNG")
    log.info("wrote pairing QR to %s", target)
    return target
