"""pynput-based keyboard injection for Windows and X11."""

from __future__ import annotations

import logging
import os
import sys
import threading
import time

from .backend import InjectionError, InputBackend, session_is_wayland

log = logging.getLogger(__name__)

_INTER_KEY_DELAY_S = 0.012


def _detail_for_platform() -> str:
    if sys.platform == "win32":
        return "pynput (Win32 SendInput)"
    if sys.platform == "darwin":
        return "pynput (Quartz CGEvent)"
    return "pynput (XTEST)"


def session_display_error() -> str | None:
    """Why mouse/keyboard injection cannot work here, or ``None``.

    Only Linux needs an X display: Windows uses SendInput and macOS uses
    Quartz CGEventPost, both of which work with ``DISPLAY`` unset.
    """
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        return "no DISPLAY (headless or Wayland without XWayland)"
    if session_is_wayland() and not os.environ.get("DISPLAY"):
        return "Wayland session without XWayland"
    return None


class PynputBackend(InputBackend):
    name = "pynput"

    def __init__(self) -> None:
        self._controller = None
        self._keys: dict[str, object] = {}
        self._lock = threading.Lock()
        self.error: str | None = None
        self.detail = ""
        self._init_controller()

    def _init_controller(self) -> None:
        problem = session_display_error()
        if problem:
            self.error = problem
            return
        try:
            from pynput.keyboard import Controller, Key
        except Exception as exc:  # ImportError, Xlib errors, permission issues
            self.error = f"{type(exc).__name__}: {exc}"
            return
        try:
            self._controller = Controller()
            self._keys = {
                "right": Key.right,
                "left": Key.left,
                "up": Key.up,
                "down": Key.down,
                "pageup": Key.page_up,
                "pagedown": Key.page_down,
                "space": Key.space,
                "home": Key.home,
                "end": Key.end,
                "enter": Key.enter,
                "f5": Key.f5,
                "escape": Key.esc,
                "b": "b",
            }
            self.detail = _detail_for_platform()
        except Exception as exc:  # pragma: no cover - platform dependent
            self.error = f"controller init failed: {exc}"
            self._controller = None

    @property
    def available(self) -> bool:
        return self._controller is not None

    def press(self, key: str) -> None:
        if self._controller is None:
            raise InjectionError(self.error or "pynput unavailable", code="injection_unavailable")
        target = self._keys.get(key)
        if target is None:
            raise InjectionError(f"unknown key {key!r}", code="injection_failed")
        with self._lock:
            try:
                self._controller.press(target)
                time.sleep(_INTER_KEY_DELAY_S)
                self._controller.release(target)
            except Exception as exc:
                raise InjectionError(f"pynput failed for {key}: {exc}") from exc
        log.debug("pynput sent %s", key)

    def close(self) -> None:
        self._controller = None
