"""QR label that always shows the complete code, at any window size.

A fixed-size pixmap in a resizable window is a bug waiting to happen: shrink
the window (or run on a small laptop screen) and the code is clipped by the
label bounds, which makes pairing impossible. This widget re-renders the QR
for the space it is actually given, at whole pixels per module and at the
screen's device pixel ratio, so the code is both complete and crisp on HiDPI.
"""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QLabel, QSizePolicy

from .qr import make_qr_pixmap

#: Below this the code is not comfortably scannable; the scroll area takes over.
MIN_SIDE_PX = 160
#: Above this the code stops growing (keeps the card balanced on tall windows).
MAX_SIDE_PX = 440
#: Re-render in steps instead of on every pixel of a drag-resize.
_STEP_PX = 8


class QrView(QLabel):
    """Square QR code label that fits and sharpens itself to its geometry."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(MIN_SIDE_PX, MIN_SIDE_PX)
        self.setMaximumSize(MAX_SIDE_PX, MAX_SIDE_PX)
        # Expanding, with a fixed sizeHint override below: the pixmap size can
        # never feed back into the layout (which would oscillate on resize).
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._uri = ""
        self._cache_key: tuple[int, float] | None = None

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt naming
        # Preferred 320 px: used when the widget is not a stretch item (the
        # stacked/mini layout), while Ignored policy lets it shrink when space
        # is tight and grow up to MAX_SIDE_PX in the wide layout.
        return QSize(320, 320)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt naming
        return QSize(MIN_SIDE_PX, MIN_SIDE_PX)

    @property
    def uri(self) -> str:
        return self._uri

    def set_uri(self, uri: str) -> None:
        """Render ``uri`` (empty string clears the code)."""
        if uri == self._uri and self._cache_key is not None:
            return
        self._uri = uri
        self._cache_key = None
        if not uri:
            self.clear()
            return
        self._rerender()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._rerender()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self._rerender()

    def _rerender(self) -> None:
        if not self._uri:
            return
        side = min(self.width(), self.height()) - 4
        if side < MIN_SIDE_PX // 2:
            return
        side = min(side, MAX_SIDE_PX)
        # Quantise *down* so the rendered square always fits the label.
        side = (side // _STEP_PX) * _STEP_PX
        dpr = max(1.0, self.devicePixelRatioF())
        key = (side, round(dpr, 2))
        if key == self._cache_key:
            return
        self._cache_key = key
        # Render at physical resolution and tag the DPR so Qt never upscales.
        pixmap = make_qr_pixmap(self._uri, int(side * dpr))
        pixmap.setDevicePixelRatio(dpr)
        self.setPixmap(pixmap)
