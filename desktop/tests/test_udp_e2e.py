from __future__ import annotations

import socket
import time

import pytest
from slidebeam.core.laser import Bounds, LaserState
from slidebeam.core.session import ClientInfo, ClientRegistry, TokenStore
from slidebeam.net.protocol import pack_motion

TOKEN = "K7M2QX"


@pytest.fixture()
def udp_server():
    from slidebeam.net.udpserver import UdpServer

    tokens = TokenStore(token=TOKEN)
    registry = ClientRegistry()
    now = time.monotonic()
    registry.add(
        ClientInfo(
            ip="127.0.0.1",
            device="Pixel 7",
            app_version="0.1.0",
            session="abc123",
            connected_at=now,
            last_seen=now,
        )
    )
    laser = LaserState(Bounds(0, 0, 1920, 1080))
    server = UdpServer(host="127.0.0.1", port=0, token_store=tokens, registry=registry, laser=laser)
    server.start()
    laser.laser_on()
    try:
        yield server, laser, registry, tokens
    finally:
        server.stop()


def _sock(source_ip: str = "127.0.0.1") -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((source_ip, 0))
    sock.settimeout(1.0)
    return sock


def _wait_applied(server, count: int = 1, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if server.counters()["applied"] >= count:
            return True
        time.sleep(0.01)
    return server.counters()["applied"] >= count


def test_valid_motion_moves_target(udp_server):
    server, laser, _registry, _tokens = udp_server
    with _sock() as sock:
        sock.sendto(pack_motion(TOKEN, seq=1, dx=0.05, dy=0.0), ("127.0.0.1", server.port))
        assert _wait_applied(server, 1)
    assert laser.snapshot()["x"] > 960.0
    assert server.counters()["received"] == 1


def test_wrong_token_dropped(udp_server):
    server, laser, _registry, _tokens = udp_server
    before = laser.snapshot()["x"]
    with _sock() as sock:
        sock.sendto(pack_motion("AAAAAA", seq=1, dx=0.05, dy=0.0), ("127.0.0.1", server.port))
        time.sleep(0.2)
    assert laser.snapshot()["x"] == before
    assert server.counters()["dropped_token"] == 1


def test_unauthenticated_source_ip_dropped(udp_server):
    server, laser, _registry, _tokens = udp_server
    before = laser.snapshot()["x"]
    try:
        with _sock("127.0.0.2") as sock:
            sock.sendto(pack_motion(TOKEN, seq=1, dx=0.05, dy=0.0), ("127.0.0.1", server.port))
            time.sleep(0.2)
    except OSError as exc:  # pragma: no cover - depends on loopback alias support
        pytest.skip(f"cannot bind 127.0.0.2: {exc}")
    assert laser.snapshot()["x"] == before
    assert server.counters()["dropped_source"] == 1


def test_inactive_laser_dropped(udp_server):
    server, laser, _registry, _tokens = udp_server
    laser.laser_off()
    with _sock() as sock:
        sock.sendto(pack_motion(TOKEN, seq=1, dx=0.05, dy=0.0), ("127.0.0.1", server.port))
        time.sleep(0.2)
    assert server.counters()["dropped_inactive"] == 1


def test_center_flag_recenters(udp_server):
    server, laser, _registry, _tokens = udp_server
    with _sock() as sock:
        sock.sendto(pack_motion(TOKEN, seq=1, dx=0.3, dy=0.0), ("127.0.0.1", server.port))
        assert _wait_applied(server, 1)
        sock.sendto(pack_motion(TOKEN, seq=2, dx=0.0, dy=0.0, center=True), ("127.0.0.1", server.port))
        assert _wait_applied(server, 2)
    assert laser.snapshot()["x"] == pytest.approx(960.0)
    assert laser.snapshot()["y"] == pytest.approx(540.0)


def test_malformed_datagram_counted(udp_server):
    server, _laser, _registry, _tokens = udp_server
    with _sock() as sock:
        sock.sendto(b"nope", ("127.0.0.1", server.port))
        time.sleep(0.2)
    counts = server.counters()
    assert counts["received"] == 1
    assert counts["dropped_len"] == 1
    assert counts["last_error"]


def test_sequence_duplicate_ignored(udp_server):
    server, laser, _registry, _tokens = udp_server
    packet = pack_motion(TOKEN, seq=9, dx=0.05, dy=0.0)
    with _sock() as sock:
        sock.sendto(packet, ("127.0.0.1", server.port))
        assert _wait_applied(server, 1)
        first_x = laser.snapshot()["x"]
        sock.sendto(packet, ("127.0.0.1", server.port))
        time.sleep(0.2)
    assert laser.snapshot()["x"] == first_x
    assert server.counters()["dropped_duplicate"] == 1
