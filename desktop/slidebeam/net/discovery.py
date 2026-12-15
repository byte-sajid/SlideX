"""Optional UDP discovery beacon (disabled by default, never carries the token).

Lets the Android app offer "find on network" for manual pairing. Bounded to a few
small broadcasts per second; ignored entirely when ``discovery_enabled`` is false.
"""

from __future__ import annotations

import json
import logging
import socket
import threading
from collections.abc import Callable

log = logging.getLogger(__name__)

INTERVAL_S = 2.0
MAGIC = "SLIDEBEAM"


class DiscoveryBeacon:
    def __init__(
        self,
        *,
        port: int,
        tcp_port: int,
        udp_port: int,
        name: str,
        ip_provider: Callable[[], str | None],
    ) -> None:
        self._port = port
        self._tcp_port = tcp_port
        self._udp_port = udp_port
        self._name = name
        self._ip_provider = ip_provider
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="discovery", daemon=True)
        self._thread.start()
        log.info("discovery beacon broadcasting on UDP %d", self._port)

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _loop(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            while not self._stop.wait(INTERVAL_S):
                ip = self._ip_provider()
                if not ip:
                    continue
                payload = json.dumps(
                    {
                        "v": 1,
                        "magic": MAGIC,
                        "name": self._name,
                        "ip": ip,
                        "tcp": self._tcp_port,
                        "udp": self._udp_port,
                    },
                    separators=(",", ":"),
                ).encode("utf-8")
                targets = {"255.255.255.255"}
                parts = ip.split(".")
                if len(parts) == 4:
                    targets.add(".".join(parts[:3] + ["255"]))
                for target in targets:
                    try:
                        sock.sendto(payload, (target, self._port))
                    except OSError as exc:
                        log.debug("discovery send to %s failed: %s", target, exc)
        finally:
            sock.close()
