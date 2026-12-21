"""Keyboard injection abstraction.

The desktop must work on Windows, X11 and (best effort) Wayland. Backends are
probed at runtime; when none is usable the app still serves the UI and answers
commands with ``injection_unavailable`` instead of failing silently.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
from abc import ABC, abstractmethod

log = logging.getLogger(__name__)

KEY_NAMES = ("right", "left", "up", "down", "pageup", "pagedown", "space", "home", "end", "enter", "f5", "escape", "b")


class InjectionError(RuntimeError):
    """Raised when a key press could not be delivered."""

    def __init__(self, message: str, code: str = "injection_failed") -> None:
        super().__init__(message)
        self.code = code


class InputBackend(ABC):
    """A keyboard injection backend."""

    name = "none"
    detail = ""

    @property
    @abstractmethod
    def available(self) -> bool:
        """Whether this backend can deliver key presses right now."""

    @abstractmethod
    def press(self, key: str) -> None:
        """Press and release a logical key from :data:`KEY_NAMES`."""

    def close(self) -> None:  # pragma: no cover - optional cleanup
        return None

    def describe(self) -> str:
        return self.detail or self.name


class NullBackend(InputBackend):
    """Fallback used when no injection mechanism exists."""

    name = "none"

    def __init__(self, detail: str = "No keyboard injection backend available") -> None:
        self.detail = detail

    @property
    def available(self) -> bool:
        return False

    def press(self, key: str) -> None:
        raise InjectionError(self.detail, code="injection_unavailable")


def session_is_wayland() -> bool:
    if not sys.platform.startswith("linux"):
        return False
    if os.environ.get("XDG_SESSION_TYPE", "").strip().lower() == "wayland":
        return True
    return bool(os.environ.get("WAYLAND_DISPLAY"))


def session_is_x11() -> bool:
    if sys.platform == "win32":
        return False
    return bool(os.environ.get("DISPLAY")) and not session_is_wayland()


def available_backends() -> list[str]:
    """Names of backends that can plausibly work in this session (cheap check)."""
    found: list[str] = []
    from .external import ExternalBackend

    # Windows and macOS always use pynput; on Linux it needs a real X display.
    if sys.platform in {"win32", "darwin"} or session_is_x11():
        try:
            import pynput  # noqa: F401
        except Exception:
            pass
        else:
            found.append("pynput")
    if session_is_wayland():
        for mechanism in ("ydotool", "wtype"):
            if ExternalBackend.probe(mechanism):
                found.append(mechanism)
        # XWayland can still inject into X11 clients.
        try:
            import pynput  # noqa: F401
        except Exception:
            pass
        else:
            if os.environ.get("DISPLAY"):
                found.append("pynput")
    return found


def create_backend(preference: str = "auto") -> InputBackend:
    """Build the best usable backend for this session.

    ``preference`` comes from config (``auto`` | ``ydotool`` | ``wtype`` | ``pynput``).
    """
    from .external import ExternalBackend
    from .pynput_backend import PynputBackend

    wayland = session_is_wayland()
    candidates: list[str]
    if preference in {"ydotool", "wtype"}:
        candidates = [preference]
    elif preference == "pynput":
        candidates = ["pynput"]
    elif wayland:
        candidates = ["ydotool", "wtype", "pynput"]
    else:
        candidates = ["pynput"]

    notes: list[str] = []
    for candidate in candidates:
        if candidate == "pynput":
            backend = PynputBackend()
            if backend.available:
                log.info("input backend: %s", backend.describe())
                return backend
            if backend.error:
                notes.append(f"pynput: {backend.error}")
        else:
            if ExternalBackend.probe(candidate):
                backend = ExternalBackend(candidate)
                if backend.available:
                    log.info("input backend: %s", backend.describe())
                    return backend
                notes.append(f"{candidate}: {backend.error or 'probe failed'}")
            else:
                notes.append(f"{candidate}: not installed")

    if wayland:
        detail = (
            "Keyboard injection unavailable — Wayland session and no helper works. "
            "Install ydotool (recommended) or wtype; see README → Wayland."
        )
    else:
        detail = "Keyboard injection unavailable — " + (
            "; ".join(notes) if notes else "install pynput (pip install pynput)"
        )
    log.warning(detail)
    return NullBackend(detail)


def wayland_hint() -> str:
    return (
        "Wayland: keyboard injection needs ydotool (ydotoold + /dev/uinput) or wtype. "
        "The laser pointer and commands still work, but slide keys will not be sent."
    )


def which_helper(name: str) -> str | None:
    return shutil.which(name)
