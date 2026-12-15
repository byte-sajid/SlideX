"""Qt widgets for the SlideBeam desktop pairing window and laser overlay."""

from __future__ import annotations

__all__ = ["LaserOverlay", "MainWindow", "virtual_screen_bounds"]


def __getattr__(name: str):
    # Import lazily so protocol/core tests do not need a QApplication.
    if name in {"LaserOverlay", "virtual_screen_bounds"}:
        from .laser_overlay import LaserOverlay, virtual_screen_bounds

        return {"LaserOverlay": LaserOverlay, "virtual_screen_bounds": virtual_screen_bounds}[name]
    if name == "MainWindow":
        from .main_window import MainWindow

        return MainWindow
    raise AttributeError(name)
