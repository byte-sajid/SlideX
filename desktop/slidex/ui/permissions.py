"""macOS permission helpers.

Sending keystrokes with ``CGEventPost`` requires the Accessibility permission;
without it pynput silently presses nothing. The laser and the pairing window
keep working, so this is a warning, never a hard failure.
"""

from __future__ import annotations

import ctypes
import logging
import sys

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices

log = logging.getLogger(__name__)

#: Deep link into System Settings → Privacy & Security → Accessibility.
ACCESSIBILITY_SETTINGS_URL = (
    "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
)
APPLICATION_SERVICES = (
    "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
)


def accessibility_trusted() -> bool | None:
    """Whether SlideX may post synthetic key events.

    ``True``/``False`` on macOS; ``None`` on platforms where the permission
    does not exist (Windows, Linux).
    """
    if sys.platform != "darwin":
        return None
    try:
        framework = ctypes.CDLL(APPLICATION_SERVICES)
        probe = framework.AXIsProcessTrusted
        probe.restype = ctypes.c_bool
        probe.argtypes = []
        return bool(probe())
    except Exception as exc:  # pragma: no cover - macOS only
        log.debug("AXIsProcessTrusted unavailable: %s", exc)
        return None


def open_accessibility_settings() -> None:
    """Open the exact System Settings pane that grants the permission."""
    QDesktopServices.openUrl(QUrl(ACCESSIBILITY_SETTINGS_URL))
