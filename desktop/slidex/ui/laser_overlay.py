"""Transparent, click-through, always-on-top laser dot overlay.

The window spans every screen, never accepts input or focus, and repaints only
the dot's bounding boxes. Rendering is driven by a 60 fps timer reading
:class:`LaserState` so incoming UDP packets never touch the GUI thread.
"""

from __future__ import annotations

import logging

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QRadialGradient
from PyQt6.QtWidgets import QWidget

from ..config import LaserSettings
from ..core.laser import Bounds, LaserState
from .macos_window import apply_overlay_behaviour
from .x11_input_shape import X11InputShape

log = logging.getLogger(__name__)

FRAME_INTERVAL_MS = 16
REASSERT_TOP_MS = 1000
HIDE_DELAY_MS = 80


def virtual_screen_bounds() -> Bounds:
    """Union of all screens; falls back to a 1080p rectangle."""
    screens = QGuiApplication.screens()
    if not screens:
        return Bounds(0, 0, 1920, 1080)
    geometry = screens[0].geometry()
    for screen in screens[1:]:
        geometry = geometry.united(screen.geometry())
    return Bounds(geometry.x(), geometry.y(), geometry.width(), geometry.height())


class LaserOverlay(QWidget):
    """A frameless translucent window that only draws the dot."""

    def __init__(self, laser: LaserState, settings: LaserSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._laser = laser
        self._settings = settings
        self._selected_screen = "all"
        self._last_rect: QRectF | None = None
        self._paint_visible = False
        self._pos: tuple[float, float] = (0.0, 0.0)

        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.Tool
        )
        if QGuiApplication.platformName() == "xcb":
            # With a frame-managing WM the client's empty input region only
            # forwards clicks to the WM frame, which then eats them. An
            # override-redirect window has no frame, so the shape is final.
            flags |= Qt.WindowType.X11BypassWindowManagerHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWindowTitle("SlideX Laser")
        self.setCursor(Qt.CursorShape.BlankCursor)

        # Qt's WindowTransparentForInput is advisory on X11; an empty X shape
        # input region is what actually lets clicks reach the desktop below.
        self._input_shape = X11InputShape()

        self._frame_timer = QTimer(self)
        self._frame_timer.setInterval(FRAME_INTERVAL_MS)
        self._frame_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._frame_timer.timeout.connect(self._on_frame)

        self._top_timer = QTimer(self)
        self._top_timer.setInterval(REASSERT_TOP_MS)
        self._top_timer.timeout.connect(self._reassert_top)

    # -- geometry -------------------------------------------------------------
    def sync_geometry(self) -> None:
        bounds = self._screen_bounds()
        self.setGeometry(bounds.x, bounds.y, bounds.width, bounds.height)
        self._laser.set_bounds(bounds)
        self.update()
        if self.isVisible():
            self._apply_click_through()

    @property
    def window_bounds(self) -> Bounds:
        return self._screen_bounds()

    def set_settings(self, settings: LaserSettings) -> None:
        self._settings = settings
        self.update()

    def set_selected_screen(self, name: str) -> None:
        self._selected_screen = name or "all"
        self.sync_geometry()

    def _screen_bounds(self) -> Bounds:
        screens = QGuiApplication.screens()
        if self._selected_screen != "all":
            for screen in screens:
                if screen.name() == self._selected_screen:
                    geometry = screen.geometry()
                    return Bounds(geometry.x(), geometry.y(), geometry.width(), geometry.height())
        return virtual_screen_bounds()

    # -- lifecycle ------------------------------------------------------------
    def start(self) -> None:
        self.sync_geometry()
        self.show()
        self.raise_()
        apply_overlay_behaviour(self)
        self._frame_timer.start()
        self._top_timer.start()

    def shutdown(self) -> None:
        self._frame_timer.stop()
        self._top_timer.stop()
        self.hide()
        self._input_shape.close()

    # -- frame loop -----------------------------------------------------------
    def _dot_rect(self, x: float, y: float) -> QRectF:
        radius = max(self._settings.glow_px, self._settings.core_px) + 2.0
        return QRectF(x - radius, y - radius, radius * 2, radius * 2)

    def _on_frame(self) -> None:
        frame = self._laser.tick()
        changed = frame.changed or frame.visible != self._paint_visible or frame.visible != self.isVisible()
        self._pos = (frame.x, frame.y)
        self._paint_visible = frame.visible

        if frame.visible and not self.isVisible():
            self.show()
            self.raise_()

        if changed:
            new_rect = self._dot_rect(frame.x, frame.y) if frame.visible else None
            if frame.visible and new_rect is not None:
                dirty = self._last_rect.united(new_rect) if self._last_rect is not None else new_rect
                self._last_rect = new_rect
                self.update(dirty.toAlignedRect())
            elif self._last_rect is not None:
                self.update(self._last_rect.toAlignedRect())
                self._last_rect = None
        if not frame.visible and self.isVisible():
            # Never leave a full-screen window mapped without a dot: on some
            # X11 window managers it swallows every click on the desktop.
            QTimer.singleShot(HIDE_DELAY_MS, self._hide_if_idle)

    def _hide_if_idle(self) -> None:
        if not self._laser.visible:
            self.hide()

    # -- painting -------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if not self._paint_visible:
            return
        x, y = self._pos
        settings = self._settings
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        color = QColor(settings.color)
        if not color.isValid():
            color = QColor("#FF2A2A")
        opacity = max(0.05, min(1.0, settings.opacity))
        center = QPointF(x, y)

        glow_radius = max(settings.glow_px, settings.core_px + 2.0)
        glow = QRadialGradient(center, glow_radius)
        glow.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), int(255 * opacity)))
        glow.setColorAt(0.22, QColor(color.red(), color.green(), color.blue(), int(190 * opacity)))
        glow.setColorAt(0.5, QColor(color.red(), color.green(), color.blue(), int(70 * opacity)))
        glow.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
        painter.setBrush(glow)
        painter.drawEllipse(center, glow_radius, glow_radius)

        core_radius = max(1.0, settings.core_px)
        core = QRadialGradient(center, core_radius)
        core.setColorAt(0.0, QColor(255, 255, 255, int(255 * opacity)))
        core.setColorAt(0.45, QColor(255, 236, 232, int(240 * opacity)))
        core.setColorAt(0.85, QColor(color.red(), color.green(), color.blue(), int(210 * opacity)))
        core.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), int(90 * opacity)))
        painter.setBrush(core)
        painter.drawEllipse(center, core_radius, core_radius)

        painter.setBrush(QColor(255, 255, 255, int(235 * opacity)))
        painter.drawEllipse(center, max(0.8, core_radius * 0.28), max(0.8, core_radius * 0.28))
        painter.end()

    # -- window management ----------------------------------------------------
    def _reassert_top(self) -> None:
        if self.isVisible() and self._paint_visible:
            self.raise_()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self.raise_()
        # Qt re-creates the platform window on some reparenting paths, and
        # AppKit resets panel behaviour on show; re-apply both every time.
        apply_overlay_behaviour(self)
        self._last_rect = None
        self._apply_click_through()

    def _apply_click_through(self) -> None:
        # The X shape API only means something on the X11 (xcb) platform.
        if QGuiApplication.platformName() != "xcb":
            return
        try:
            window_id = int(self.winId())
            shaped = self._input_shape.make_transparent(window_id)
            log.debug(
                "overlay click-through: platform=%s winId=0x%x shaped=%s available=%s",
                QGuiApplication.platformName(),
                window_id,
                shaped,
                self._input_shape.available,
            )
        except (TypeError, ValueError) as exc:  # pragma: no cover - defensive
            log.debug("could not shape overlay window: %s", exc)

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().hideEvent(event)
        self._last_rect = None
