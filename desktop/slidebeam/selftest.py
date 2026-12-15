"""Headless self-test: proves the desktop plumbing without a display.

Run with ``python -m slidebeam --headless-selftest`` (CI uses this). It starts the
real TCP/UDP servers on loopback, performs a handshake, injects a command through
a recording backend, streams a motion packet and inspects the laser state.
"""

from __future__ import annotations

import json
import socket
import time
from collections.abc import Callable

from . import APP_NAME, __version__
from .config import Config
from .core.controller import Controller
from .core.laser import Bounds
from .input.backend import InputBackend
from .net.protocol import pack_motion

_qapp = None


def _ensure_qapp():
    """Create (and keep a strong reference to) a QCoreApplication for queued signals."""
    global _qapp
    from PyQt6.QtCore import QCoreApplication

    if _qapp is None:
        _qapp = QCoreApplication.instance() or QCoreApplication([])
    return _qapp


class RecordingBackend(InputBackend):
    """Captures key presses instead of touching the real OS."""

    name = "selftest"
    detail = "recording backend (no OS injection)"

    def __init__(self) -> None:
        self.keys: list[str] = []

    @property
    def available(self) -> bool:
        return True

    def press(self, key: str) -> None:
        self.keys.append(key)


def _free_port(socktype: int) -> int:
    sock = socket.socket(socket.AF_INET, socktype)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


class _Client:
    def __init__(self, port: int) -> None:
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=3.0)
        self.sock.settimeout(3.0)
        self.buffer = b""

    def send(self, payload: dict) -> None:
        payload.setdefault("v", 1)
        self.sock.sendall(json.dumps(payload).encode() + b"\n")

    def recv(self) -> dict:
        while b"\n" not in self.buffer:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("server closed the connection")
            self.buffer += chunk
        line, _, self.buffer = self.buffer.partition(b"\n")
        return json.loads(line)

    def recv_until(self, kind: str, limit: int = 6) -> dict:
        """Read frames until ``type == kind`` (servers push ``state`` at any time)."""
        seen: list[str] = []
        for _ in range(limit):
            message = self.recv()
            seen.append(str(message.get("type")))
            if message.get("type") == kind:
                return message
        raise ConnectionError(f"expected {kind!r}, saw {seen}")

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


def _pump(predicate: Callable[[], bool], timeout: float = 3.0) -> bool:
    app = _ensure_qapp()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return predicate()


def run_selftest() -> int:
    _ensure_qapp()
    tcp_port = _free_port(socket.SOCK_STREAM)
    udp_port = _free_port(socket.SOCK_DGRAM)
    while udp_port == tcp_port:
        udp_port = _free_port(socket.SOCK_DGRAM)

    config = Config.from_dict(
        {
            "bind_address": "127.0.0.1",
            "tcp_port": tcp_port,
            "udp_port": udp_port,
            "discovery_enabled": False,
            "persist_token": False,
            "log_level": "WARNING",
        }
    )
    backend = RecordingBackend()
    controller = Controller(config, bounds=Bounds(0, 0, 1920, 1080), backend=backend)
    checks: list[dict[str, object]] = []
    client: _Client | None = None

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    try:
        controller.start()
        check("tcp_listening", controller.tcp.running, f"port {controller.tcp.port}")
        check("udp_listening", controller.udp.running, f"port {controller.udp.port}")
        token = controller.tokens.token

        client = _Client(controller.tcp.port)
        client.send({"type": "hello", "token": token, "device": "selftest", "app": __version__, "udp": True})
        welcome = client.recv_until("welcome")
        check("handshake", welcome.get("type") == "welcome", json.dumps(welcome)[:120])
        check("welcome_screen", isinstance(welcome.get("screen"), dict))
        check("registry", controller.registry.get("127.0.0.1") is not None)

        client.send({"type": "ping", "t": 1234})
        pong = client.recv_until("pong")
        check("heartbeat", pong.get("type") == "pong" and pong.get("t") == 1234)

        client.send({"type": "cmd", "action": "next", "id": "s-1", "ack": True})
        dispatched = _pump(lambda: backend.keys == ["right"])
        ack = client.recv_until("ack") if dispatched else {}
        check("command_dispatch", dispatched, f"keys={backend.keys}")
        check("command_ack", ack.get("ok") is True, json.dumps(ack)[:120])

        client.send({"type": "cmd", "action": "laser_on", "id": "s-2", "ack": True})
        active = _pump(lambda: controller.laser.active)
        check("laser_on", active)
        if active:
            x_before = float(controller.laser.snapshot()["x"])
            udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                udp.sendto(
                    pack_motion(token, 1, 0.1, 0.0),
                    ("127.0.0.1", controller.udp.port),
                )
                applied = _pump(lambda: int(controller.udp.counters()["applied"] or 0) >= 1)
            finally:
                udp.close()
            check("udp_motion", applied, f"port {controller.udp.port}")
            check("laser_moved", float(controller.laser.snapshot()["x"]) > x_before)

        client.send({"type": "cmd", "action": "laser_off", "id": "s-3", "ack": True})
        check("laser_off", _pump(lambda: not controller.laser.active))

        client.send({"type": "bye"})
        check("bye", _pump(lambda: controller.registry.count() == 0))
    except Exception as exc:  # noqa: BLE001 - report everything, never traceback in selftest
        check("exception", False, f"{type(exc).__name__}: {exc}")
    finally:
        if client is not None:
            client.close()
        controller.stop()

    ok = all(bool(item["ok"]) for item in checks) and len(checks) >= 10
    report = {
        "app": APP_NAME,
        "version": __version__,
        "ok": ok,
        "checks": checks,
        "backend": backend.name,
    }
    print(json.dumps(report, indent=2))
    return 0 if ok else 1
