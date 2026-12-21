"""Configuration model, defaults and persistence for SlideX.

The on-disk format is documented in docs/PROTOCOL.md section 5. Unknown keys are
ignored, invalid values fall back to their defaults and log a warning -- the app
must always start, even with a corrupted config file.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import APP_NAME, APP_SLUG

log = logging.getLogger(__name__)

DEFAULT_TCP_PORT = 8765
DEFAULT_UDP_PORT = 8766
DEFAULT_DISCOVERY_PORT = 8767
DEFAULT_GAIN_PX_PER_RAD = 900.0
DEFAULT_SMOOTHING = 0.45
DEFAULT_AUTO_HIDE_MS = 1000
DEFAULT_HEARTBEAT_MS = 2000
DEFAULT_MAX_DELTA_RAD = 0.35
DEFAULT_TIMER_SECONDS = 600
PRESENTATION_KEYS = ("right", "left", "up", "down", "pageup", "pagedown", "space", "home", "end", "enter", "b", "f5", "escape")

_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


def config_dir() -> Path:
    """Return the per-user configuration directory (created on demand)."""
    override = os.environ.get("SLIDEX_CONFIG_DIR")
    if override:
        path = Path(override).expanduser()
    elif sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        path = Path(base) / APP_NAME
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
        path = Path(base) / APP_SLUG
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return config_dir() / "config.json"


def token_path() -> Path:
    return config_dir() / "token"


def log_path() -> Path:
    return config_dir() / "slidex.log"


def _warn(key: str, value: Any, fallback: Any) -> None:
    log.warning("config: invalid value for %r (%r), using %r", key, value, fallback)


def _as_bool(key: str, value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in {"1", "true", "yes", "on"}:
        return True
    if isinstance(value, str) and value.lower() in {"0", "false", "no", "off"}:
        return False
    if value is None:
        _warn(key, value, default)
        return default
    _warn(key, value, default)
    return default


def _as_int(key: str, value: Any, default: int, lo: int, hi: int) -> int:
    try:
        if isinstance(value, bool):
            raise TypeError("bool is not an int")
        result = int(value)
    except (TypeError, ValueError):
        _warn(key, value, default)
        return default
    if not lo <= result <= hi:
        _warn(key, value, default)
        return default
    return result


def _as_float(key: str, value: Any, default: float, lo: float, hi: float) -> float:
    try:
        if isinstance(value, bool):
            raise TypeError("bool is not a float")
        result = float(value)
    except (TypeError, ValueError):
        _warn(key, value, default)
        return default
    if result != result:  # NaN
        _warn(key, value, default)
        return default
    return min(hi, max(lo, result))


@dataclass
class LaserSettings:
    core_px: float = 7.0
    glow_px: float = 30.0
    color: str = "#FF2A2A"
    opacity: float = 0.95

    @classmethod
    def from_dict(cls, raw: Any) -> LaserSettings:
        defaults = cls()
        if not isinstance(raw, dict):
            if raw is not None:
                _warn("laser", raw, "defaults")
            return defaults
        return cls(
            core_px=_as_float("laser.core_px", raw.get("core_px", defaults.core_px), defaults.core_px, 1.0, 40.0),
            glow_px=_as_float("laser.glow_px", raw.get("glow_px", defaults.glow_px), defaults.glow_px, 2.0, 120.0),
            color=(
                raw["color"]
                if isinstance(raw.get("color"), str) and _COLOR_RE.match(raw["color"])
                else defaults.color
            ),
            opacity=_as_float("laser.opacity", raw.get("opacity", defaults.opacity), defaults.opacity, 0.1, 1.0),
        )


@dataclass
class Config:
    tcp_port: int = DEFAULT_TCP_PORT
    udp_port: int = DEFAULT_UDP_PORT
    discovery_port: int = DEFAULT_DISCOVERY_PORT
    discovery_enabled: bool = False
    persist_token: bool = True
    bind_address: str = "0.0.0.0"
    preferred_ip: str | None = None
    gain_px_per_rad: float = DEFAULT_GAIN_PX_PER_RAD
    invert_x: bool = False
    invert_y: bool = False
    laser: LaserSettings = field(default_factory=LaserSettings)
    smoothing: float = DEFAULT_SMOOTHING
    auto_hide_laser_ms: int = DEFAULT_AUTO_HIDE_MS
    laser_screen: str = "all"
    timer_seconds: int = DEFAULT_TIMER_SECONDS
    timer_mode: str = "countdown"
    remote_actions: dict[str, str] = field(default_factory=lambda: {
        "next": "right", "prev": "left", "start": "f5", "exit": "escape", "black": "b",
    })
    wayland_backend: str = "auto"
    log_level: str = "INFO"

    # -- serialisation ---------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["laser"] = asdict(self.laser)
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Config:
        cfg = cls()
        cfg.tcp_port = _as_int("tcp_port", raw.get("tcp_port", cfg.tcp_port), cfg.tcp_port, 1, 65535)
        cfg.udp_port = _as_int("udp_port", raw.get("udp_port", cfg.udp_port), cfg.udp_port, 1, 65535)
        if cfg.udp_port == cfg.tcp_port:
            _warn("udp_port", cfg.udp_port, DEFAULT_UDP_PORT if DEFAULT_UDP_PORT != cfg.tcp_port else cfg.tcp_port + 1)
            cfg.udp_port = DEFAULT_UDP_PORT if DEFAULT_UDP_PORT != cfg.tcp_port else cfg.tcp_port + 1
        cfg.discovery_port = _as_int(
            "discovery_port", raw.get("discovery_port", cfg.discovery_port), cfg.discovery_port, 1, 65535
        )
        cfg.discovery_enabled = _as_bool("discovery_enabled", raw.get("discovery_enabled"), cfg.discovery_enabled)
        cfg.persist_token = _as_bool("persist_token", raw.get("persist_token"), cfg.persist_token)
        bind = raw.get("bind_address", cfg.bind_address)
        cfg.bind_address = bind if isinstance(bind, str) and bind.strip() else cfg.bind_address

        preferred = raw.get("preferred_ip", cfg.preferred_ip)
        if preferred is None:
            cfg.preferred_ip = None
        elif isinstance(preferred, str) and _looks_like_ipv4(preferred.strip()):
            cfg.preferred_ip = preferred.strip()
        else:
            _warn("preferred_ip", preferred, None)
            cfg.preferred_ip = None

        cfg.gain_px_per_rad = _as_float(
            "gain_px_per_rad", raw.get("gain_px_per_rad"), cfg.gain_px_per_rad, 100.0, 5000.0
        )
        cfg.invert_x = _as_bool("invert_x", raw.get("invert_x"), cfg.invert_x)
        cfg.invert_y = _as_bool("invert_y", raw.get("invert_y"), cfg.invert_y)
        cfg.laser = LaserSettings.from_dict(raw.get("laser"))
        cfg.smoothing = _as_float("smoothing", raw.get("smoothing"), cfg.smoothing, 0.05, 1.0)
        cfg.auto_hide_laser_ms = _as_int(
            "auto_hide_laser_ms", raw.get("auto_hide_laser_ms"), cfg.auto_hide_laser_ms, 100, 60000
        )
        screen = raw.get("laser_screen", cfg.laser_screen)
        cfg.laser_screen = screen if isinstance(screen, str) and screen.strip() else "all"
        cfg.timer_seconds = _as_int("timer_seconds", raw.get("timer_seconds", cfg.timer_seconds), cfg.timer_seconds, 60, 86400)
        mode = raw.get("timer_mode", cfg.timer_mode)
        cfg.timer_mode = mode if mode in {"elapsed", "countdown"} else "countdown"
        actions = raw.get("remote_actions", {})
        if isinstance(actions, dict):
            cfg.remote_actions = dict(cfg.remote_actions)
            for action in ("next", "prev", "start", "exit", "black"):
                key = actions.get(action)
                if key in PRESENTATION_KEYS:
                    cfg.remote_actions[action] = key
        backend = raw.get("wayland_backend", cfg.wayland_backend)
        cfg.wayland_backend = backend if backend in {"auto", "ydotool", "wtype", "pynput"} else cfg.wayland_backend
        level = str(raw.get("log_level", cfg.log_level)).upper()
        cfg.log_level = level if level in _LOG_LEVELS else cfg.log_level
        return cfg

    # -- disk I/O --------------------------------------------------------------
    @classmethod
    def load(cls, path: Path | None = None) -> Config:
        path = path or config_path()
        if not path.exists():
            cfg = cls()
            try:
                cfg.save(path)
            except OSError as exc:  # read-only home, bundle sandbox, ...
                log.warning("could not write default config to %s: %s", path, exc)
            return cfg
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.error("could not read %s (%s); using defaults", path, exc)
            return cls()
        if not isinstance(raw, dict):
            log.error("%s does not contain a JSON object; using defaults", path)
            return cls()
        return cls.from_dict(raw)

    def save(self, path: Path | None = None) -> None:
        path = path or config_path()
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        try:
            path.chmod(0o600)
        except OSError:
            pass


def _looks_like_ipv4(text: str) -> bool:
    parts = text.split(".")
    if len(parts) != 4:
        return False
    return all(part.isdigit() and 0 <= int(part) <= 255 for part in parts)


# -- persisted token ----------------------------------------------------------


def load_persisted_token() -> str | None:
    try:
        token = token_path().read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return token or None


def save_persisted_token(token: str) -> None:
    path = token_path()
    try:
        path.write_text(token + "\n", encoding="ascii")
        path.chmod(0o600)
    except OSError as exc:
        log.warning("could not persist session token: %s", exc)


def clear_persisted_token() -> None:
    try:
        token_path().unlink(missing_ok=True)
    except OSError as exc:
        log.warning("could not remove persisted token: %s", exc)
