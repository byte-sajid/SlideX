"""Overlay lifecycle: the full-screen window must never linger without a dot.

A mapped-but-transparent full-screen window swallows X11 clicks on some window
managers, so hiding it the moment the dot disappears is a safety requirement.
"""

from __future__ import annotations

from slidex.config import LaserSettings
from slidex.core.laser import Bounds, LaserState


def make_overlay():
    from slidex.ui.laser_overlay import LaserOverlay

    laser = LaserState(Bounds(0, 0, 400, 300), auto_hide_ms=1000)
    overlay = LaserOverlay(laser, LaserSettings())
    overlay.setGeometry(0, 0, 400, 300)
    return laser, overlay


def test_overlay_shows_with_dot(qapp):
    laser, overlay = make_overlay()
    overlay.show()
    laser.laser_on()
    laser.tick()
    overlay._on_frame()
    assert overlay.isVisible() is True
    overlay.shutdown()


def test_overlay_hides_when_dot_auto_hides_while_laser_active(qapp):
    laser, overlay = make_overlay()
    overlay.show()
    laser.laser_on()
    laser.tick()
    overlay._on_frame()
    assert overlay.isVisible() is True

    # No motion for longer than auto_hide_ms: the dot goes away but the phone
    # still "holds" the laser; the window must be hidden, not left mapped.
    laser._last_motion -= 2.0  # noqa: SLF001 - simulate idle time deterministically
    laser.tick()
    overlay._on_frame()
    overlay._hide_if_idle()
    assert laser.active is True
    assert laser.visible is False
    assert overlay.isVisible() is False
    overlay.shutdown()


def test_overlay_hides_on_laser_off(qapp):
    laser, overlay = make_overlay()
    overlay.show()
    laser.laser_on()
    laser.tick()
    overlay._on_frame()
    laser.laser_off()
    overlay._on_frame()
    overlay._hide_if_idle()
    assert overlay.isVisible() is False
    overlay.shutdown()
