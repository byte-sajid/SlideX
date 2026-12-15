"""Click-through for Qt windows on X11.

``Qt.WindowTransparentForInput`` is advisory and is not honoured by every
X11 window manager/stack, which leaves a full-screen overlay eating every
click on the desktop. Setting an *empty X Shape input region* is the
authoritative fix: the server then routes pointer events to the window below.

No extra Python dependency — libX11/libXext are loaded with ctypes and are
present wherever a Qt X11 session runs. On other platforms this is a no-op.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import sys

log = logging.getLogger(__name__)

_SHAPE_INPUT = 2
_SHAPE_SET = 0
_UNSORTED = 0


def _load_libraries():
    if not sys.platform.startswith("linux"):
        return None
    try:
        x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        xext = ctypes.CDLL(ctypes.util.find_library("Xext") or "libXext.so.6")
    except OSError as exc:  # pragma: no cover - depends on the host
        log.debug("X11 click-through unavailable: %s", exc)
        return None

    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XFlush.argtypes = [ctypes.c_void_p]
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    xext.XShapeCombineRectangles.restype = None
    xext.XShapeCombineRectangles.argtypes = [
        ctypes.c_void_p,  # Display *
        ctypes.c_ulong,  # Window
        ctypes.c_int,  # int kind
        ctypes.c_int,  # int xOffset
        ctypes.c_int,  # int yOffset
        ctypes.c_void_p,  # XRectangle *rectangles
        ctypes.c_int,  # int n_rects
        ctypes.c_int,  # int op
        ctypes.c_int,  # int ordering
    ]
    return x11, xext


class X11InputShape:
    """Owns one X display connection used only for setting input regions."""

    def __init__(self) -> None:
        self.available = False
        self._x11 = None
        self._xext = None
        self._display = None
        loaded = _load_libraries()
        if loaded is None:
            return
        self._x11, self._xext = loaded
        try:
            self._display = self._x11.XOpenDisplay(None)
        except (AttributeError, OSError) as exc:  # pragma: no cover
            log.debug("XOpenDisplay failed: %s", exc)
            self._display = None
        self.available = bool(self._display)

    def make_transparent(self, window_id: int) -> bool:
        """Give *window_id* an empty input region so clicks pass through."""
        if not self.available or not window_id:
            return False
        try:
            self._xext.XShapeCombineRectangles(
                self._display,
                ctypes.c_ulong(int(window_id)),
                _SHAPE_INPUT,
                0,
                0,
                None,
                0,
                _SHAPE_SET,
                _UNSORTED,
            )
            self._x11.XFlush(self._display)
            return True
        except (AttributeError, OSError) as exc:  # pragma: no cover
            log.debug("input shape failed: %s", exc)
            return False

    def close(self) -> None:
        if self._display:
            try:
                self._x11.XCloseDisplay(self._display)
            except (AttributeError, OSError):  # pragma: no cover
                pass
            self._display = None
        self.available = False
