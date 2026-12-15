"""Low-latency UDP motion receiver.

No Qt signals per packet: the receiver mutates :class:`LaserState` under its own
lock and the 60 fps render timer picks the result up. That keeps the Qt event
loop free at 60 packets/second.
"""

from __future__ import annotations

import logging
import socket
import threading
import time
from dataclasses import dataclass

from ..core.laser import LaserState
from ..core.session import ClientRegistry, TokenStore
from .protocol import MAX_MOTION_DELTA_RAD, MotionPacketError, validate_motion

log = logging.getLogger(__name__)

_LOG_INTERVAL_S = 5.0


@dataclass
class UdpStats:
    received: int = 0
    applied: int = 0
    dropped_len: int = 0
    dropped_token: int = 0
    dropped_source: int = 0
    dropped_inactive: int = 0
    dropped_duplicate: int = 0
    last_error: str | None = None
    last_packet_at: float = 0.0


class UdpServer:
    """Receives 20-byte motion datagrams and drives the laser dot."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        token_store: TokenStore,
        registry: ClientRegistry,
        laser: LaserState,
        max_delta: float = MAX_MOTION_DELTA_RAD,
    ) -> None:
        self._host = host
        self._port = port
        self._tokens = token_store
        self._registry = registry
        self._laser = laser
        self._max_delta = max_delta
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._log_guard: dict[str, float] = {}
        self.stats = UdpStats()
        self._stats_lock = threading.Lock()

    @property
    def port(self) -> int:
        return self._port

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((self._host, self._port))
        except OSError:
            sock.close()
            raise
        self._port = sock.getsockname()[1]
        sock.settimeout(0.3)
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="udp-motion", daemon=True)
        self._thread.start()
        log.info("UDP motion receiver listening on %s:%d", self._host, self._port)

    def stop(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        log.info("UDP motion receiver stopped")

    def counters(self) -> dict[str, int | float | str | None]:
        with self._stats_lock:
            return {
                "received": self.stats.received,
                "applied": self.stats.applied,
                "dropped_len": self.stats.dropped_len,
                "dropped_token": self.stats.dropped_token,
                "dropped_source": self.stats.dropped_source,
                "dropped_inactive": self.stats.dropped_inactive,
                "dropped_duplicate": self.stats.dropped_duplicate,
                "last_error": self.stats.last_error,
                "age_ms": int((time.monotonic() - self.stats.last_packet_at) * 1000)
                if self.stats.last_packet_at
                else None,
            }

    # -- internals ------------------------------------------------------------
    def _loop(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                data, addr = self._sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError as exc:
                if not self._stop.is_set():
                    log.error("UDP receive failed: %s", exc)
                break
            self._handle(data, addr[0])

    def _handle(self, data: bytes, ip: str) -> None:
        with self._stats_lock:
            self.stats.received += 1
            self.stats.last_packet_at = time.monotonic()
        try:
            packet = validate_motion(
                data,
                self._tokens.token,
                laser_active=self._laser.active,
                source_ip=ip,
                allowed_ips=self._registry.ips(),
                max_delta=self._max_delta,
            )
        except MotionPacketError as exc:
            with self._stats_lock:
                if exc.code == "bad_token":
                    self.stats.dropped_token += 1
                elif exc.code == "bad_source":
                    self.stats.dropped_source += 1
                elif exc.code in {"inactive", "bad_flags"}:
                    self.stats.dropped_inactive += 1
                elif exc.code == "bad_len":
                    self.stats.dropped_len += 1
                self.stats.last_error = exc.message
            self._throttled_log(exc.code, "dropped motion from %s: %s", ip, exc.message)
            return

        if packet.center:
            self._laser.recenter()
            with self._stats_lock:
                self.stats.applied += 1
            return

        if self._laser.apply_motion(packet.dx, packet.dy, packet.seq):
            with self._stats_lock:
                self.stats.applied += 1
        else:
            with self._stats_lock:
                self.stats.dropped_duplicate += 1

    def _throttled_log(self, key: str, message: str, *args: object) -> None:
        now = time.monotonic()
        last = self._log_guard.get(key, 0.0)
        if now - last >= _LOG_INTERVAL_S:
            self._log_guard[key] = now
            log.debug(message, *args)
