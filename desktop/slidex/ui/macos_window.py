"""Native macOS window tweaks that Qt cannot express.

SlideX's laser overlay must float above *other applications'* fullscreen
windows (Keynote, PowerPoint, Google Slides). On macOS that requires the
underlying ``NSWindow`` to join every Space and to be marked as a fullscreen
auxiliary window; Qt window flags do not map to any of it.

Everything here is a no-op off macOS and never raises into the UI.
"""

from __future__ import annotations

import logging
import sys

from PyQt6.QtWidgets import QWidget

log = logging.getLogger(__name__)

#: Above normal, floating and fullscreen windows; below system alerts.
OVERLAY_LEVEL_NAME = "NSScreenSaverWindowLevel"


def _ns_window(widget: QWidget):
    """Return the ``NSWindow`` backing a Qt widget, or ``None``."""
    import objc

    view = objc.objc_object(c_void_p=int(widget.winId()))
    if view is None:
        return None
    return view.window()


def apply_overlay_behaviour(widget: QWidget) -> bool:
    """Make ``widget`` visible over every Space and fullscreen app.

    Returns ``True`` when the native window was configured, ``False`` when the
    platform is not macOS or PyObjC is missing.
    """
    if sys.platform != "darwin":
        return False

    try:
        from AppKit import (
            NSScreenSaverWindowLevel,
            NSWindowCollectionBehaviorCanJoinAllSpaces,
            NSWindowCollectionBehaviorFullScreenAuxiliary,
            NSWindowCollectionBehaviorIgnoresCycle,
            NSWindowCollectionBehaviorStationary,
        )
    except Exception as exc:  # pragma: no cover - macOS only
        log.debug("AppKit unavailable, overlay stays a plain window: %s", exc)
        return False

    try:
        window = _ns_window(widget)
        if window is None:
            return False
        behaviour = (
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorFullScreenAuxiliary
            | NSWindowCollectionBehaviorStationary
            | NSWindowCollectionBehaviorIgnoresCycle
        )
        window.setCollectionBehavior_(behaviour)
        window.setLevel_(NSScreenSaverWindowLevel)
        window.setIgnoresMouseEvents_(True)
        window.setHidesOnDeactivate_(False)
        window.setCanHide_(False)
        window.setOpaque_(False)
        window.setHasShadow_(False)
        # Keep the Objective-C wrapper alive with the widget; without this the
        # window can be released between repaints on some Qt versions.
        widget._ns_window = window  # noqa: SLF001 - deliberate lifetime anchor
        return True
    except Exception as exc:  # pragma: no cover - macOS only
        log.warning("could not configure the macOS overlay window: %s", exc)
        return False
