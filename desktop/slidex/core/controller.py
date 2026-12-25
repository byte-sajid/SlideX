"""Command router: turns authenticated protocol messages into OS key presses and
laser state changes, and keeps the UI informed via Qt signals.
"""

from __future__ import annotations

import logging
import sys

from PyQt6.QtCore import QObject, pyqtSignal

from .. import APP_NAME, __version__
from ..config import (
    Config,
    load_persisted_token,
    save_persisted_token,
)
from ..input.backend import (
    InjectionError,
    InputBackend,
    create_backend,
    session_is_wayland,
)
from ..net.discovery import DiscoveryBeacon
from ..net.netinfo import best_ip, display_hostname, firewall_hints, snapshot
from ..net.protocol import (
    KEYBOARD_ACTIONS,
    LASER_ACTIONS,
    MAX_MOTION_DELTA_RAD,
    PROTOCOL_VERSION,
    describe_action,
)
from ..net.tcpserver import HELLO_TIMEOUT_S, TcpServer
from ..net.udpserver import UdpServer
from .laser import Bounds, LaserState
from .session import AuthLimiter, ClientRegistry, TokenStore

log = logging.getLogger(__name__)


def virtual_bounds_from_screens(screens) -> Bounds:
    if not screens:
        return Bounds(0, 0, 1920, 1080)
    geometry = screens[0].geometry()
    for screen in screens[1:]:
        geometry = geometry.united(screen.geometry())
    return Bounds(geometry.x(), geometry.y(), geometry.width(), geometry.height())


class Controller(QObject):
    """Owns every runtime service and exposes a small API to the UI."""

    activity = pyqtSignal(str, str)  # message, level: info|ok|warn|error
    clients_changed = pyqtSignal()
    laser_changed = pyqtSignal(bool)  # visible
    state_changed = pyqtSignal()
    laser_settings_changed = pyqtSignal(object)

    def __init__(
        self,
        config: Config,
        *,
        bounds: Bounds | None = None,
        backend: InputBackend | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.backend: InputBackend = backend or create_backend(config.wayland_backend)
        self.tokens = TokenStore(
            persist=save_persisted_token if config.persist_token else None,
            loaded=load_persisted_token() if config.persist_token else None,
        )
        self.limiter = AuthLimiter()
        self.registry = ClientRegistry()
        self.laser = LaserState(
            bounds or Bounds(0, 0, 1920, 1080),
            gain_px_per_rad=config.gain_px_per_rad,
            smoothing=config.smoothing,
            auto_hide_ms=config.auto_hide_laser_ms,
            invert_x=config.invert_x,
            invert_y=config.invert_y,
            screen=config.laser_screen,
        )
        self.tcp = TcpServer(
            host=config.bind_address,
            port=config.tcp_port,
            token_store=self.tokens,
            limiter=self.limiter,
            registry=self.registry,
            welcome_factory=self._welcome_payload,
            parent=self,
        )
        self.udp = UdpServer(
            host=config.bind_address,
            port=config.udp_port,
            token_store=self.tokens,
            registry=self.registry,
            laser=self.laser,
        )
        self.discovery: DiscoveryBeacon | None = None
        self._discovery_enabled_runtime = False
        self._started = False
        self._black_active = False

        self.tcp.command_received.connect(self._on_command)
        self.tcp.settings_received.connect(self._on_remote_settings)
        self.tcp.client_connected.connect(self._on_client_connected)
        self.tcp.client_disconnected.connect(self._on_client_disconnected)
        self.tcp.protocol_event.connect(lambda msg: self.activity.emit(msg, "info"))
        self.tcp.connection_error.connect(lambda msg: self.activity.emit(msg, "error"))

    # -- lifecycle ------------------------------------------------------------
    @property
    def started(self) -> bool:
        return self._started

    def start(self) -> None:
        if self._started:
            return
        self.tcp.start()
        self.udp.start()
        if self.config.discovery_enabled:
            self.discovery = DiscoveryBeacon(
                port=self.config.discovery_port,
                tcp_port=self.config.tcp_port,
                udp_port=self.config.udp_port,
                name=display_hostname(),
                ip_provider=lambda: best_ip(self.config.preferred_ip),
            )
            self.discovery.start()
            self._discovery_enabled_runtime = True
        self._started = True
        self.activity.emit(
            f"Listening on TCP {self.config.tcp_port} / UDP {self.config.udp_port} "
            f"({self.backend.describe()})",
            "ok",
        )
        if session_is_wayland() and not self.backend.available:
            self.activity.emit(
                "Wayland without ydotool/wtype: slide keys will not be sent (laser still works).",
                "warn",
            )
        if self.config.bind_address not in {"0.0.0.0", "::", ""}:
            self.activity.emit(
                f"Bound to {self.config.bind_address}: phones can only connect if they can route "
                "to that address. Set bind_address to 0.0.0.0 unless you meant to restrict it.",
                "warn",
            )

    def stop(self) -> None:
        if not self._started:
            return
        try:
            if self._black_active and self.backend.available:
                # Leave the projector in a sane state instead of a black slide.
                try:
                    self.backend.press("escape")
                    log.info("sent Escape on shutdown to leave black-screen mode")
                except InjectionError as exc:
                    log.warning("could not reset black screen: %s", exc)
            self.laser.laser_off()
            self.laser_changed.emit(False)
        finally:
            if self.discovery is not None:
                self.discovery.stop()
                self.discovery = None
            self._discovery_enabled_runtime = False
            self.tcp.stop()
            self.udp.stop()
            self.backend.close()
            self._started = False
            log.info("controller stopped")

    # -- protocol payloads ----------------------------------------------------
    def _welcome_payload(self, session: str) -> dict[str, object]:
        return {
            "v": PROTOCOL_VERSION,
            "type": "welcome",
            "session": session,
            "server": APP_NAME,
            "version": __version__,
            "os": "windows" if sys.platform == "win32" else "linux",
            "screen": {
                "x": self.laser.bounds.x,
                "y": self.laser.bounds.y,
                "width": self.laser.bounds.width,
                "height": self.laser.bounds.height,
            },
            "features": ["laser", "udp", "volume", "recenter"],
            "heartbeat_ms": 2000,
            "max_delta_rad": MAX_MOTION_DELTA_RAD,
        }

    def state_payload(self) -> dict[str, object]:
        stats = self.udp.counters()
        return {
            "v": PROTOCOL_VERSION,
            "type": "state",
            "laser": self.laser.active,
            "clients": self.registry.count(),
            "input_backend": self.backend.name,
            "udp_applied": stats["applied"],
        }

    def broadcast_state(self) -> None:
        self.tcp.broadcast(self.state_payload())

    # -- command handling -----------------------------------------------------
    def _on_command(self, action: str, msg_id: str, ip: str) -> None:
        ok, error = self.execute(action, ip)
        if msg_id:
            self.tcp.send_ack(ip, msg_id, ok, error)
        self.state_changed.emit()

    def execute(self, action: str, ip: str = "") -> tuple[bool, str | None]:
        """Run an action locally. Called from the Qt thread via the queued signal."""
        device = self.registry.get(ip)
        who = device.display_name if device else (ip or "local")

        if action in KEYBOARD_ACTIONS:
            key = self.config.remote_actions.get(action, KEYBOARD_ACTIONS[action]) if action != "stop" else "escape"
            if not self.backend.available:
                log.warning("cannot inject %s: %s", key, self.backend.describe())
                self.activity.emit(f"{who}: {describe_action(action)} failed — {self.backend.describe()}", "error")
                return False, "injection_unavailable"
            try:
                self.backend.press(key)
            except InjectionError as exc:
                log.error("injection of %s failed: %s", key, exc)
                self.activity.emit(f"{who}: {describe_action(action)} failed — {exc}", "error")
                return False, exc.code
            if action == "black":
                self._black_active = not self._black_active
            elif action in {"exit", "stop"}:
                self._black_active = False
            log.info("injected %s for %s", key, who)
            self.activity.emit(f"{who}: {describe_action(action)}", "info")
            return True, None

        if action in LASER_ACTIONS:
            if action == "laser_on":
                self.laser.laser_on(recenter=True)
                self.laser_changed.emit(True)
                log.info("laser on for %s", who)
                self.activity.emit(f"{who}: laser on", "info")
            elif action == "laser_off":
                self.laser.laser_off()
                self.laser_changed.emit(False)
                log.info("laser off for %s", who)
                self.activity.emit(f"{who}: laser off", "info")
            else:
                self.laser.recenter()
                log.info("laser recentered for %s", who)
                self.activity.emit(f"{who}: laser recentered", "info")
            self.broadcast_state()
            return True, None

        return False, "unknown_action"

    # -- token / backend ------------------------------------------------------
    def rotate_token(self) -> str:
        token = self.tokens.rotate()
        log.info("session token rotated")
        self.activity.emit("Session token regenerated — all remotes disconnected", "warn")
        self.tcp.disconnect_all()
        self.broadcast_state()
        return token

    def refresh_backend(self) -> InputBackend:
        self.backend.close()
        self.backend = create_backend(self.config.wayland_backend)
        self.activity.emit(f"Input backend: {self.backend.describe()}", "ok" if self.backend.available else "warn")
        self.state_changed.emit()
        return self.backend

    def set_laser_bounds(self, bounds: Bounds) -> None:
        self.laser.set_bounds(self._selected_screen_bounds() if self.config.laser_screen != "all" else bounds)
        self.state_changed.emit()

    def apply_config(self) -> None:
        self.laser.configure(
            gain_px_per_rad=self.config.gain_px_per_rad,
            smoothing=self.config.smoothing,
            auto_hide_ms=self.config.auto_hide_laser_ms,
            invert_x=self.config.invert_x,
            invert_y=self.config.invert_y,
            screen=self.config.laser_screen,
        )
        self.laser.set_bounds(self._selected_screen_bounds())
        self.laser_settings_changed.emit(self.config.laser)
        self._apply_custom_actions()
        self.state_changed.emit()

    def _selected_screen_bounds(self) -> Bounds:
        from PyQt6.QtGui import QGuiApplication

        screens = QGuiApplication.screens()
        if self.config.laser_screen != "all":
            for screen in screens:
                if screen.name() == self.config.laser_screen:
                    geometry = screen.geometry()
                    return Bounds(geometry.x(), geometry.y(), geometry.width(), geometry.height())
        bounds = virtual_bounds_from_screens(screens)
        return bounds

    def update_laser_settings(self, settings) -> None:
        self.config.laser = settings
        self.laser_settings_changed.emit(settings)
        self._publish_laser_settings()

    def _on_remote_settings(self, ip: str, raw: object) -> None:
        """Apply validated laser appearance settings from an authenticated remote."""
        from ..config import LaserSettings

        if not isinstance(raw, dict):
            return
        current = self.config.laser
        candidate = LaserSettings.from_dict({
            "core_px": raw.get("core_px", current.core_px),
            "glow_px": raw.get("glow_px", current.glow_px),
            "color": raw.get("color", current.color),
            "opacity": raw.get("opacity", current.opacity),
        })
        if candidate == current:
            return
        self.config.laser = candidate
        self.laser_settings_changed.emit(candidate)
        self._publish_laser_settings()
        try:
            self.config.save()
        except OSError as exc:
            self.activity.emit(f"Could not save pointer appearance from {ip}: {exc}", "warn")
        else:
            self.activity.emit(f"Pointer appearance updated by remote {ip}", "info")

    def restart_discovery(self) -> None:
        if self.discovery is not None:
            self.discovery.stop()
            self.discovery = None
        if self.config.discovery_enabled and self._started:
            self.discovery = DiscoveryBeacon(
                port=self.config.discovery_port,
                tcp_port=self.config.tcp_port,
                udp_port=self.config.udp_port,
                name=display_hostname(),
                ip_provider=lambda: best_ip(self.config.preferred_ip),
            )
            self.discovery.start()
            self._discovery_enabled_runtime = True
        else:
            self._discovery_enabled_runtime = False
        self.activity.emit(
            "Network discovery enabled (token is never broadcast)." if self.discovery else "Network discovery disabled.",
            "info",
        )

    def set_remote_action(self, action: str, key: str) -> None:
        from ..config import PRESENTATION_KEYS

        if action not in {"next", "prev", "start", "exit", "black"} or key not in PRESENTATION_KEYS:
            raise ValueError("unsupported presentation action or key")
        self.config.remote_actions[action] = key
        self.config.save()
        self.push_remote_settings()

    def _apply_custom_actions(self) -> None:
        """Publish the host's presentation-only key map to connected remotes."""
        frame = {
            "type": "settings",
            "actions": self.config.remote_actions,
        }
        self.tcp.broadcast(frame)

    def _publish_laser_settings(self) -> None:
        self.tcp.broadcast({
            "type": "settings",
            "laser": {
                "core_px": self.config.laser.core_px,
                "glow_px": self.config.laser.glow_px,
                "color": self.config.laser.color,
                "opacity": self.config.laser.opacity,
            },
        })

    def push_remote_settings(self) -> None:
        self._apply_custom_actions()

    # -- UI signals -----------------------------------------------------------
    def _on_client_connected(self, ip: str, device: str) -> None:
        self.activity.emit(f"{device} connected from {ip}", "ok")
        self.clients_changed.emit()
        self.broadcast_state()
        self._publish_laser_settings()
        # Connection callbacks are emitted after welcome; send the extension
        # frame only to clients that support it (legacy peers can ignore it).
        self._apply_custom_actions()

    def _on_client_disconnected(self, ip: str) -> None:
        # A dropped phone must never leave a stray dot on the projector.
        if self.registry.count() == 0 and self.laser.active:
            self.laser.laser_off()
            self.laser_changed.emit(False)
            self.activity.emit("All remotes disconnected — laser off", "info")
        self.clients_changed.emit()
        self.broadcast_state()

    # -- diagnostics ----------------------------------------------------------
    def static_diagnostics(self) -> dict[str, object]:
        """Facts that do not depend on the servers being up.

        ``--diagnose`` still has to answer "why can the phone not connect?"
        when the ports are already taken, so this part is reported even when
        binding fails.
        """
        ranked, default_ip = snapshot()
        return {
            "bind": f"{self.config.bind_address}:{self.config.tcp_port}/udp {self.config.udp_port}",
            "backend": self.backend.describe(),
            "backend_available": self.backend.available,
            "wayland": session_is_wayland(),
            "interfaces": [f"{iface.name}={iface.ip} score={iface.score}" for iface in ranked],
            "default_route_ip": default_ip,
            "best_ip": ranked[0].ip if ranked else None,
            "token_masked": self.tokens.masked(),
            "hello_timeout_s": HELLO_TIMEOUT_S,
            "bind_local_only": self.config.bind_address not in {"0.0.0.0", "::", ""},
            "firewall": firewall_hints(self.config.tcp_port, self.config.udp_port),
        }

    def diagnostics(self) -> dict[str, object]:
        report = self.static_diagnostics()
        report.update(
            {
                "tcp_listening": self.tcp.running,
                "udp_listening": self.udp.running,
                "clients": self.registry.count(),
                "laser": self.laser.snapshot(),
                "udp": self.udp.counters(),
            }
        )
        return report

    def local_ip(self) -> str | None:
        return best_ip(self.config.preferred_ip)
