from __future__ import annotations

import json
import socket
import time
from collections.abc import Callable

import pytest
from slidebeam.core.session import AuthLimiter, ClientRegistry, TokenStore

TOKEN = "K7M2QX"


def pump_until(condition: Callable[[], bool], timeout: float = 3.0) -> bool:
    from PyQt6.QtCore import QCoreApplication

    app = QCoreApplication.instance()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if app is not None:
            app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    if app is not None:
        app.processEvents()
    return condition()


@pytest.fixture(scope="session", autouse=True)
def qapp():
    from PyQt6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])
    yield app


@pytest.fixture()
def tcp_server():
    from slidebeam.net.tcpserver import TcpServer

    tokens = TokenStore(token=TOKEN)
    limiter = AuthLimiter()
    registry = ClientRegistry()
    events: dict[str, list] = {"connected": [], "disconnected": [], "commands": [], "log": []}
    server = TcpServer(
        host="127.0.0.1",
        port=0,
        token_store=tokens,
        limiter=limiter,
        registry=registry,
        welcome_factory=lambda session: {
            "type": "welcome",
            "session": session,
            "server": "SlideBeam",
            "features": ["laser"],
        },
    )
    server.client_connected.connect(lambda ip, dev: events["connected"].append((ip, dev)))
    server.client_disconnected.connect(lambda ip: events["disconnected"].append(ip))
    server.command_received.connect(lambda action, msg_id, ip: events["commands"].append((action, msg_id, ip)))
    server.protocol_event.connect(lambda msg: events["log"].append(msg))
    server.start()
    try:
        yield server, tokens, registry, events, limiter
    finally:
        server.stop()


class Client:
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

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def hello(client: Client, token: str = TOKEN, device: str = "Pixel 7") -> None:
    client.send({"type": "hello", "token": token, "device": device, "app": "0.1.0", "udp": True})


def test_handshake_welcome_and_registry(tcp_server):
    server, _tokens, registry, events, _limiter = tcp_server
    with Client(server.port) as client:
        hello(client)
        welcome = client.recv()
        assert welcome["type"] == "welcome"
        assert welcome["v"] == 1
        assert len(welcome["session"]) == 6
        assert registry.get("127.0.0.1").device == "Pixel 7"
        assert pump_until(lambda: events["connected"] == [("127.0.0.1", "Pixel 7")])
        client.send({"type": "bye"})
    assert pump_until(lambda: events["disconnected"] == ["127.0.0.1"])


def test_bad_token_rejected_and_rate_limited(tcp_server):
    server, _tokens, _registry, _events, limiter = tcp_server
    with Client(server.port) as client:
        hello(client, token="AAAAAA")
        reply = client.recv()
        assert reply["type"] == "auth_error" and reply["code"] == "bad_token"
        assert reply["retry_after_ms"] == 5000
    with Client(server.port) as client:
        hello(client, token="AAAAAA")
        assert client.recv()["code"] == "bad_token"
    with Client(server.port) as client:
        hello(client, token="AAAAAA")
        reply = client.recv()
        assert reply["type"] == "auth_error" and reply["code"] == "banned"
    assert limiter.is_banned("127.0.0.1")

    # even the correct token is refused while banned
    with Client(server.port) as client:
        hello(client)
        assert client.recv()["code"] == "banned"


def test_heartbeat_roundtrip(tcp_server):
    server, _tokens, _registry, _events, _limiter = tcp_server
    with Client(server.port) as client:
        hello(client)
        client.recv()
        started = time.monotonic()
        client.send({"type": "ping", "t": 1765800123456})
        pong = client.recv()
        assert pong["type"] == "pong"
        assert pong["t"] == 1765800123456
        assert isinstance(pong["server_t"], int)
        assert time.monotonic() - started < 2.0


def test_command_dispatch_and_ack(tcp_server):
    server, _tokens, _registry, events, _limiter = tcp_server
    with Client(server.port) as client:
        hello(client)
        client.recv()
        client.send({"type": "cmd", "action": "next", "id": "c-17", "ack": True})
        assert pump_until(lambda: events["commands"] == [("next", "c-17", "127.0.0.1")])
        server.send_ack("127.0.0.1", "c-17", True)
        ack = client.recv()
        assert ack == {"v": 1, "type": "ack", "id": "c-17", "ok": True}

        client.send({"type": "cmd", "action": "teleport", "id": "c-18", "ack": True})
        bad = client.recv()
        assert bad["ok"] is False and bad["error"] == "unknown_action"


def test_non_hello_first_frame_is_rejected(tcp_server):
    server, *_ = tcp_server
    with Client(server.port) as client:
        client.send({"type": "cmd", "action": "next"})
        reply = client.recv()
        assert reply["type"] == "error" and reply["code"] == "bad_request"


def test_missing_token_is_rejected(tcp_server):
    server, *_ = tcp_server
    with Client(server.port) as client:
        client.send({"type": "hello"})
        assert client.recv()["code"] == "missing_token"


def test_oversized_frame_closes_connection(tcp_server):
    server, *_ = tcp_server
    with Client(server.port) as client:
        hello(client)
        client.recv()
        client.sock.sendall(b'{"v":1,"type":"x","pad":"' + b"a" * 9000 + b'"}\n')
        try:
            reply = client.recv()
            assert reply["code"] == "frame_too_large"
        except ConnectionError:
            pass


def test_unknown_message_type_keeps_connection(tcp_server):
    server, *_ = tcp_server
    with Client(server.port) as client:
        hello(client)
        client.recv()
        client.send({"type": "warp"})
        assert client.recv()["code"] == "unknown_type"
        client.send({"type": "ping", "t": 5})
        assert client.recv()["type"] == "pong"


def test_token_rotation_kicks_clients_and_old_token_fails(tcp_server):
    server, tokens, _registry, _events, _limiter = tcp_server
    with Client(server.port) as first:
        hello(first)
        first.recv()
        new_token = tokens.rotate()
        assert new_token != TOKEN
        server.disconnect_all()
        with pytest.raises((ConnectionError, OSError, socket.timeout)):
            first.recv()
        with Client(server.port) as stale:
            hello(stale, token=TOKEN)
            assert stale.recv()["code"] == "bad_token"
        with Client(server.port) as fresh:
            hello(fresh, token=new_token)
            assert fresh.recv()["type"] == "welcome"


def test_port_in_use_raises(tcp_server):
    from slidebeam.net.tcpserver import TcpServer

    server, tokens, _registry, _events, _limiter = tcp_server
    second = TcpServer(
        host="127.0.0.1",
        port=server.port,
        token_store=tokens,
        limiter=AuthLimiter(),
        registry=ClientRegistry(),
        welcome_factory=lambda session: {"type": "welcome", "session": session},
    )
    with pytest.raises(OSError):
        second.start()
