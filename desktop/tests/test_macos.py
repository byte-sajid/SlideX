"""macOS helpers: permission probe, native overlay tweaks, no-ops elsewhere."""

from __future__ import annotations

import sys

from slidex.ui import macos_window, permissions


def test_accessibility_probe_is_none_off_macos(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert permissions.accessibility_trusted() is None


def test_accessibility_probe_reads_the_framework(monkeypatch):
    class _Probe:
        restype = None
        argtypes = None

        def __init__(self, value: bool) -> None:
            self.value = value

        def __call__(self) -> bool:
            return self.value

    class _Framework:
        def __init__(self, value: bool) -> None:
            self.AXIsProcessTrusted = _Probe(value)

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(permissions.ctypes, "CDLL", lambda _path: _Framework(True))
    assert permissions.accessibility_trusted() is True

    monkeypatch.setattr(permissions.ctypes, "CDLL", lambda _path: _Framework(False))
    assert permissions.accessibility_trusted() is False


def test_accessibility_probe_survives_a_missing_framework(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")

    def boom(_path: str):
        raise OSError("no such framework")

    monkeypatch.setattr(permissions.ctypes, "CDLL", boom)
    # Unknown beats blocking the UI: the banner simply stays hidden.
    assert permissions.accessibility_trusted() is None


def test_overlay_behaviour_is_a_noop_off_macos(monkeypatch, qapp):
    from PyQt6.QtWidgets import QWidget

    monkeypatch.setattr(sys, "platform", "linux")
    widget = QWidget()
    assert macos_window.apply_overlay_behaviour(widget) is False
    widget.deleteLater()


def test_overlay_behaviour_skips_non_cocoa_platforms(monkeypatch, qapp):
    """--headless-selftest and the test suite run offscreen; winId is not an NSView."""
    from PyQt6.QtWidgets import QWidget

    monkeypatch.setattr(sys, "platform", "darwin")
    widget = QWidget()
    widget.show()
    qapp.processEvents()
    # Must return without dereferencing the dummy offscreen handle (segfault).
    assert macos_window.apply_overlay_behaviour(widget) is False
    widget.hide()
    widget.deleteLater()
