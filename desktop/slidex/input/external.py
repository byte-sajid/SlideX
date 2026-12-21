"""Wayland injection via the ``ydotool`` or ``wtype`` CLI helpers."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import threading
from pathlib import Path

from .backend import InjectionError, InputBackend

log = logging.getLogger(__name__)

# Linux evdev key codes (input-event-codes.h)
_EVDEV_CODES = {
    "right": 106,
    "left": 105,
    "up": 103,
    "down": 108,
    "pageup": 104,
    "pagedown": 109,
    "space": 57,
    "home": 102,
    "end": 107,
    "enter": 28,
    "f5": 63,
    "escape": 1,
    "b": 48,
}

# XKB keysym names accepted by wtype
_WTYPE_KEYS = {
    "right": "Right",
    "left": "Left",
    "up": "Up",
    "down": "Down",
    "pageup": "Page_Up",
    "pagedown": "Page_Down",
    "space": "space",
    "home": "Home",
    "end": "End",
    "enter": "Return",
    "f5": "F5",
    "escape": "Escape",
    "b": "b",
}

_YDOTOOL_SOCKETS = (
    "/run/ydotoold/socket",
    "/run/user/{uid}/.ydotool_socket",
    "/tmp/.ydotool_socket",
)


def _ydotool_socket_paths() -> list[Path]:
    override = os.environ.get("YDOTOOL_SOCKET")
    paths: list[Path] = []
    if override:
        paths.append(Path(override))
    uid = os.getuid() if hasattr(os, "getuid") else 0
    for template in _YDOTOOL_SOCKETS:
        paths.append(Path(template.format(uid=uid)))
    return paths


class ExternalBackend(InputBackend):
    """Runs a short-lived helper process per key press."""

    def __init__(self, mechanism: str) -> None:
        if mechanism not in {"ydotool", "wtype"}:
            raise ValueError(f"unsupported mechanism {mechanism!r}")
        self.name = mechanism
        self._binary = shutil.which(mechanism)
        self._lock = threading.Lock()
        self.error: str | None = None
        self.detail = ""
        if not self._binary:
            self.error = f"{mechanism} not found in PATH"
            return
        if mechanism == "ydotool":
            candidates = _ydotool_socket_paths()
            if not any(path.exists() for path in candidates):
                self.error = "ydotoold socket not found (start ydotoold)"
                return
            self.detail = "ydotool (uinput)"
        else:
            if not os.environ.get("WAYLAND_DISPLAY"):
                self.error = "WAYLAND_DISPLAY not set"
                return
            self.detail = "wtype (virtual-keyboard)"

    @property
    def available(self) -> bool:
        return self._binary is not None and self.error is None

    @classmethod
    def probe(cls, mechanism: str) -> bool:
        binary = shutil.which(mechanism)
        if not binary:
            return False
        if mechanism == "ydotool":
            return any(path.exists() for path in _ydotool_socket_paths())
        return bool(os.environ.get("WAYLAND_DISPLAY"))

    def _command(self, key: str) -> list[str]:
        if self.name == "ydotool":
            code = _EVDEV_CODES.get(key)
            if code is None:
                raise InjectionError(f"unknown key {key!r}")
            return [self._binary or "ydotool", "key", f"{code}:1", f"{code}:0"]
        keysym = _WTYPE_KEYS.get(key)
        if keysym is None:
            raise InjectionError(f"unknown key {key!r}")
        return [self._binary or "wtype", "-k", keysym]

    def press(self, key: str) -> None:
        if not self.available:
            raise InjectionError(self.error or f"{self.name} unavailable", code="injection_unavailable")
        cmd = self._command(key)
        with self._lock:
            try:
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise InjectionError(f"{self.name} invocation failed: {exc}") from exc
        if result.returncode != 0:
            stderr = (result.stderr or "").strip().splitlines()
            reason = stderr[-1] if stderr else f"exit code {result.returncode}"
            raise InjectionError(f"{self.name} failed: {reason}")
        log.debug("%s sent %s", self.name, key)
