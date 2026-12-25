"""Authenticated TCP control channel.

Wire format: newline-delimited JSON (see docs/PROTOCOL.md §2). One accept thread,
one reader thread per client, and Qt signals for every state change so the UI can
stay on the main thread.
"""

from __future__ import annotations

import logging
import secrets
import socket
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from PyQt6.QtCore import QObject, pyqtSignal

from ..core.session import AuthLimiter, ClientInfo, ClientRegistry, TokenStore
from .protocol import (
    ACTIONS,
    MAX_FRAME_BYTES,
    PROTOCOL_VERSION,
    ProtocolError,
    decode_message,
    encode_message,
)

log = logging.getLogger(__name__)

HELLO_TIMEOUT_S = 5.0
IDLE_TIMEOUT_S = 15.0
COMMAND_RATE_WINDOW_S = 1.0
COMMAND_RATE_PER_WINDOW = 30
SOCKET_POLL_S = 0.25


class _LineReader:
    """Buffered LF-delimited reader with a hard frame-size cap."""

    def __init__(self, sock: socket.socket) -> None:
        self._sock = sock
        self._buf = bytearray()
        self.eof = False

    def readline(self, deadline: float) -> bytes | None:
        """Return one frame without its LF, or None on timeout/EOF."""
        while True:
            idx = self._buf.find(b"\n")
            if idx >= 0:
                line = bytes(self._buf[:idx])
                del self._buf[: idx + 1]
                if len(line) > MAX_FRAME_BYTES:
                    raise ProtocolError("frame_too_large", "frame exceeds 8192 bytes")
                return line.rstrip(b"\r")
            if len(self._buf) > MAX_FRAME_BYTES:
                raise ProtocolError("frame_too_large", "frame exceeds 8192 bytes")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            self._sock.settimeout(min(SOCKET_POLL_S, remaining))
            try:
                chunk = self._sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                self.eof = True
                return None
            if not chunk:
                self.eof = True
                return None
            self._buf.extend(chunk)


@dataclass
class _Connection:
    ip: str
    sock: socket.socket
    session: str
    device: str
    app_version: str
    send_lock: threading.Lock = field(default_factory=threading.Lock)
    cmd_times: deque[float] = field(default_factory=deque)
    last_rate_warning: float = 0.0

    def send(self, payload: dict[str, object]) -> bool:
        try:
            data = encode_message(payload)
        except ProtocolError as exc:
            log.error("cannot encode outgoing frame: %s", exc.message)
            return False
        with self.send_lock:
            try:
                self.sock.sendall(data)
                return True
            except OSError as exc:
                log.debug("send to %s failed: %s", self.ip, exc)
                return False


class TcpServer(QObject):
    """Accepts Android clients, authenticates them, and dispatches commands."""

    client_connected = pyqtSignal(str, str)  # ip, device
    client_disconnected = pyqtSignal(str)  # ip
    command_received = pyqtSignal(str, str, str)  # action, msg_id, ip
    settings_received = pyqtSignal(str, object)  # ip, raw settings dict
    protocol_event = pyqtSignal(str)  # human readable line for the activity log
    connection_error = pyqtSignal(str)  # fatal server error after start

    def __init__(
        self,
        *,
        host: str,
        port: int,
        token_store: TokenStore,
        limiter: AuthLimiter,
        registry: ClientRegistry,
        welcome_factory: Callable[[str], dict[str, object]],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._host = host
        self._port = port
        self._tokens = token_store
        self._limiter = limiter
        self._registry = registry
        self._welcome_factory = welcome_factory
        self._stop = threading.Event()
        self._listener: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._client_threads: list[threading.Thread] = []
        self._conns: dict[str, _Connection] = {}
        self._conns_lock = threading.Lock()
        self._running = False

    # -- lifecycle ------------------------------------------------------------
    @property
    def port(self) -> int:
        return self._port

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> None:
        """Bind and start accepting. Raises OSError when the port is in use."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform != "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self._host, self._port))
        sock.listen(8)
        sock.settimeout(SOCKET_POLL_S)
        self._port = sock.getsockname()[1]
        self._listener = sock
        self._stop.clear()
        self._running = True
        self._accept_thread = threading.Thread(target=self._accept_loop, name="tcp-accept", daemon=True)
        self._accept_thread.start()
        log.info("TCP control server listening on %s:%d", self._host, self._port)

    def stop(self) -> None:
        self._stop.set()
        self._running = False
        with self._conns_lock:
            conns = list(self._conns.values())
        for conn in conns:
            conn.send({"v": PROTOCOL_VERSION, "type": "shutdown"})
            try:
                conn.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                conn.sock.close()
            except OSError:
                pass
        if self._listener is not None:
            try:
                self._listener.close()
            except OSError:
                pass
            self._listener = None
        if self._accept_thread is not None:
            self._accept_thread.join(timeout=2.0)
            self._accept_thread = None
        deadline = time.monotonic() + 2.0
        for thread in list(self._client_threads):
            thread.join(timeout=max(0.0, deadline - time.monotonic()))
        self._client_threads.clear()
        with self._conns_lock:
            self._conns.clear()
        log.info("TCP control server stopped")

    # -- accept loop ----------------------------------------------------------
    def _accept_loop(self) -> None:
        assert self._listener is not None
        while not self._stop.is_set():
            try:
                client_sock, addr = self._listener.accept()
            except socket.timeout:
                continue
            except OSError as exc:
                if not self._stop.is_set():
                    log.error("accept failed: %s", exc)
                    self.connection_error.emit(f"Accept failed: {exc}")
                break
            thread = threading.Thread(
                target=self._client_loop,
                args=(client_sock, addr),
                name=f"tcp-client-{addr[0]}",
                daemon=True,
            )
            self._client_threads = [t for t in self._client_threads if t.is_alive()]
            self._client_threads.append(thread)
            thread.start()

    # -- per-client loop ------------------------------------------------------
    def _client_loop(self, sock: socket.socket, addr: tuple[str, int]) -> None:
        ip = addr[0]
        session = secrets.token_hex(3)
        conn: _Connection | None = None
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            _enable_keepalive(sock)
            sock.settimeout(SOCKET_POLL_S)
            reader = _LineReader(sock)

            if self._limiter.is_banned(ip):
                self._send_auth_error(sock, "banned", "Too many failed attempts", reconnect_hint=True)
                return

            line = reader.readline(time.monotonic() + HELLO_TIMEOUT_S)
            if line is None:
                log.info("client %s connected without hello (%s)", ip, "timeout" if not reader.eof else "EOF")
                return
            try:
                payload = decode_message(line)
            except ProtocolError as exc:
                code = "unsupported_version" if exc.code == "unsupported_version" else exc.code
                self._send_auth_error(sock, code, exc.message)
                log.warning("handshake rejected from %s: %s", ip, exc.message)
                return

            if payload.get("type") != "hello":
                sock.sendall(encode_message({"type": "error", "code": "bad_request", "message": "hello required first"}))
                return

            token = payload.get("token")
            if not isinstance(token, str) or not token:
                self._limiter.record_failure(ip)
                self._send_auth_error(sock, "missing_token", "Session token required")
                log.warning("handshake from %s missing token", ip)
                return
            if not self._tokens.matches(token):
                banned = self._limiter.record_failure(ip)
                if banned:
                    self._send_auth_error(sock, "banned", "Too many failed attempts", reconnect_hint=True)
                    log.warning("banned %s after repeated bad tokens", ip)
                    self.protocol_event.emit(f"Banned {ip} after repeated bad tokens")
                else:
                    self._send_auth_error(sock, "bad_token", "Invalid session token")
                    log.warning("bad token from %s", ip)
                    self.protocol_event.emit(f"Rejected {ip}: invalid token")
                return

            device = _sanitize_label(payload.get("device"), default="Android device")
            app_version = _sanitize_label(payload.get("app"), default="?")
            self._limiter.record_success(ip)

            conn = _Connection(ip=ip, sock=sock, session=session, device=device, app_version=app_version)
            with self._conns_lock:
                self._conns[ip] = conn
            now = time.monotonic()
            self._registry.add(
                ClientInfo(
                    ip=ip,
                    device=device,
                    app_version=app_version,
                    session=session,
                    connected_at=now,
                    last_seen=now,
                )
            )
            if not conn.send(self._welcome_factory(session)):
                return
            log.info("client %s (%s) authenticated as session %s", ip, device, session)
            self.protocol_event.emit(f"{device} connected from {ip}")
            self.client_connected.emit(ip, device)

            self._serve(conn, reader)
        except Exception as exc:  # pragma: no cover - defensive
            log.exception("client loop crashed for %s: %s", ip, exc)
        finally:
            with self._conns_lock:
                current = self._conns.get(ip)
                if current is not None and current.session == session:
                    self._conns.pop(ip, None)
            removed = self._registry.remove_session(ip, session)
            try:
                sock.close()
            except OSError:
                pass
            if removed is not None and conn is not None:
                log.info("client %s disconnected", ip)
                self.protocol_event.emit(f"{removed.display_name} disconnected")
                self.client_disconnected.emit(ip)

    def _serve(self, conn: _Connection, reader: _LineReader) -> None:
        while not self._stop.is_set():
            deadline = time.monotonic() + IDLE_TIMEOUT_S
            try:
                line = reader.readline(deadline)
            except ProtocolError as exc:
                conn.send({"type": "error", "code": exc.code, "message": exc.message})
                return
            if line is None:
                if reader.eof:
                    log.info("client %s closed the connection", conn.ip)
                else:
                    conn.send({"type": "error", "code": "timeout", "message": "idle timeout"})
                    log.info("client %s timed out", conn.ip)
                return
            if not line.strip():
                continue
            try:
                payload = decode_message(line)
            except ProtocolError as exc:
                conn.send({"type": "error", "code": exc.code, "message": exc.message})
                if exc.code == "frame_too_large":
                    return
                continue

            kind = str(payload["type"])
            if kind == "ping":
                now_ms = int(time.time() * 1000)
                conn.send({"type": "pong", "t": payload.get("t"), "server_t": now_ms})
                self._registry.touch(conn.ip)
            elif kind == "cmd":
                self._handle_cmd(conn, payload)
            elif kind == "settings":
                settings = payload.get("laser")
                if isinstance(settings, dict):
                    self.settings_received.emit(conn.ip, settings)
                else:
                    conn.send({"type": "error", "code": "bad_settings", "message": "laser settings must be an object"})
            elif kind == "bye":
                log.info("client %s said bye", conn.ip)
                return
            elif kind == "hello":
                conn.send({"type": "error", "code": "bad_request", "message": "already authenticated"})
            else:
                conn.send({"type": "error", "code": "unknown_type", "message": f"unsupported type {kind!r}"})

    def _handle_cmd(self, conn: _Connection, payload: dict[str, object]) -> None:
        msg_id = payload.get("id")
        msg_id = str(msg_id)[:32] if msg_id is not None else ""
        want_ack = bool(payload.get("ack", False))
        action = payload.get("action")
        if not isinstance(action, str) or action not in ACTIONS:
            if want_ack:
                conn.send({"type": "ack", "id": msg_id, "ok": False, "error": "unknown_action"})
            else:
                conn.send({"type": "error", "code": "unknown_action", "message": f"unsupported action {action!r}"})
            return

        now = time.monotonic()
        while conn.cmd_times and conn.cmd_times[0] < now - COMMAND_RATE_WINDOW_S:
            conn.cmd_times.popleft()
        if len(conn.cmd_times) >= COMMAND_RATE_PER_WINDOW:
            if now - conn.last_rate_warning > 1.0:
                conn.last_rate_warning = now
                conn.send({"type": "error", "code": "rate_limited", "message": "too many commands"})
                log.warning("rate limited %s", conn.ip)
            return
        conn.cmd_times.append(now)
        self._registry.touch(conn.ip)
        self.command_received.emit(action, msg_id, conn.ip)

    # -- outbound helpers -----------------------------------------------------
    def send_to(self, ip: str, payload: dict[str, object]) -> bool:
        with self._conns_lock:
            conn = self._conns.get(ip)
        return conn.send(payload) if conn is not None else False

    def send_ack(self, ip: str, msg_id: str, ok: bool, error: str | None = None) -> None:
        if not msg_id:
            return
        payload: dict[str, object] = {"type": "ack", "id": msg_id, "ok": ok}
        if error:
            payload["error"] = error
        self.send_to(ip, payload)

    def broadcast(self, payload: dict[str, object]) -> None:
        with self._conns_lock:
            conns = list(self._conns.values())
        for conn in conns:
            conn.send(payload)

    def disconnect_all(self) -> None:
        with self._conns_lock:
            conns = list(self._conns.values())
        for conn in conns:
            try:
                conn.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    @staticmethod
    def _send_auth_error(
        sock: socket.socket,
        code: str,
        message: str,
        *,
        reconnect_hint: bool = False,
    ) -> None:
        retry = 5000 if reconnect_hint or code == "bad_token" else 0
        payload = {"type": "auth_error", "code": code, "message": message, "retry_after_ms": retry}
        try:
            sock.sendall(encode_message(payload))
        except OSError:
            pass


def _enable_keepalive(sock: socket.socket) -> None:
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if hasattr(socket, "TCP_KEEPIDLE"):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 60)
        if hasattr(socket, "TCP_KEEPINTVL"):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 10)
        if hasattr(socket, "TCP_KEEPCNT"):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
        if hasattr(socket, "SIO_KEEPALIVE_VALS") and sys.platform == "win32":
            sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, 60_000, 10_000))  # type: ignore[attr-defined]
    except OSError:
        pass


def _sanitize_label(value: object, *, default: str, limit: int = 48) -> str:
    if not isinstance(value, str):
        return default
    cleaned = "".join(ch for ch in value if ch.isprintable()).strip()
    return cleaned[:limit] or default
