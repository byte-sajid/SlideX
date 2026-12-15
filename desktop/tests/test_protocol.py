from __future__ import annotations

import math
import struct

import pytest
from slidebeam.net import protocol as p


def test_token_shape_and_alphabet():
    seen = set()
    for _ in range(200):
        token = p.make_token()
        assert len(token) == 6
        assert set(token) <= set(p.TOKEN_ALPHABET)
        assert not (set(token) & set("01ILO"))
        assert p.is_valid_token(token)
        seen.add(token)
    assert len(seen) > 190  # collision probability is negligible


@pytest.mark.parametrize("bad", ["", "ABC", "ABC1234", "abc123", "ABCDE0", "ABCDEI", "AB CD1", "ABCDE!"])
def test_invalid_tokens(bad):
    assert not p.is_valid_token(bad)


def test_pairing_uri_roundtrip():
    uri = p.build_pairing_uri("192.168.43.117", 8765, 8766, "K7M2QX")
    assert uri == "slidebeam://192.168.43.117:8765:8766:K7M2QX"
    parsed = p.parse_pairing_uri(uri)
    assert parsed == p.PairingUri("192.168.43.117", 8765, 8766, "K7M2QX")
    assert str(parsed) == uri


def test_pairing_uri_lowercase_token_is_upcased():
    parsed = p.parse_pairing_uri("slidebeam://10.0.0.5:8765:8766:k7m2qx")
    assert parsed.token == "K7M2QX"


@pytest.mark.parametrize(
    "uri",
    [
        "http://10.0.0.5:8765:8766:K7M2QX",
        "slidebeam:/10.0.0.5:8765:8766:K7M2QX",
        "slidebeam://10.0.0.5:8765:8766",
        "slidebeam://10.0.0.5:8765:8766:K7M2QX/",
        "slidebeam://10.0.0.5:8765:8765:K7M2QX",
        "slidebeam://10.0.0.5:0:8766:K7M2QX",
        "slidebeam://10.0.0.5:70000:8766:K7M2QX",
        "slidebeam://010.0.0.5:8765:8766:K7M2QX",
        "slidebeam://127.0.0.1:8765:8766:K7M2QX",
        "slidebeam://localhost:8765:8766:K7M2QX",
        "slidebeam://10.0.0.5:8765:8766:ABC",
        "slidebeam://10.0.0.5:8765:8766:K7M2QX?x=1",
        "slidebeam://10.0.0.5 :8765:8766:K7M2QX",
        "",
    ],
)
def test_pairing_uri_rejects(uri):
    with pytest.raises(p.PairingUriError):
        p.parse_pairing_uri(uri)


def test_build_rejects_loopback():
    with pytest.raises(p.PairingUriError):
        p.build_pairing_uri("127.0.0.1", 8765, 8766, "K7M2QX")


def test_frame_roundtrip_and_trailing_newline():
    data = p.encode_message({"type": "ping", "t": 123})
    assert data.endswith(b"\n") and b" " not in data
    payload = p.decode_message(data.rstrip(b"\n"))
    assert payload["type"] == "ping" and payload["v"] == 1 and payload["t"] == 123


def test_frame_accepts_crlf_and_whitespace():
    assert p.decode_message(b'  {"type":"bye","v":1}  \r')["type"] == "bye"


def test_frame_rejects_bad_payloads():
    with pytest.raises(p.ProtocolError) as exc:
        p.decode_message(b"not json")
    assert exc.value.code == "bad_request"
    with pytest.raises(p.ProtocolError) as exc:
        p.decode_message(b'{"v":2,"type":"ping"}')
    assert exc.value.code == "unsupported_version"
    with pytest.raises(p.ProtocolError):
        p.decode_message(b'{"type":"ping"}')
    with pytest.raises(p.ProtocolError):
        p.decode_message(b'{"v":1}')
    with pytest.raises(p.ProtocolError):
        p.decode_message(b"[1,2,3]")
    with pytest.raises(p.ProtocolError):
        p.decode_message(b'{"v":true,"type":"ping"}')


def test_frame_size_limits():
    big = b'{"v":1,"type":"x","pad":"' + b"a" * (p.MAX_FRAME_BYTES + 10) + b'"}'
    with pytest.raises(p.ProtocolError) as exc:
        p.decode_message(big)
    assert exc.value.code == "frame_too_large"
    with pytest.raises(p.ProtocolError):
        p.encode_message({"type": "x", "pad": "a" * (p.MAX_FRAME_BYTES + 10)})


def test_actions_cover_protocol_doc():
    assert set(p.ACTIONS) == {
        "next",
        "prev",
        "start",
        "exit",
        "black",
        "laser_on",
        "laser_off",
        "recenter",
        "stop",
    }
    assert p.KEYBOARD_ACTIONS["next"] == "right"
    assert p.KEYBOARD_ACTIONS["prev"] == "left"
    assert p.KEYBOARD_ACTIONS["start"] == "f5"
    assert p.KEYBOARD_ACTIONS["exit"] == "escape"
    assert p.KEYBOARD_ACTIONS["black"] == "b"


def test_motion_packet_layout_is_documented_20_bytes():
    data = p.pack_motion("K7M2QX", seq=7, dx=0.01, dy=-0.02)
    assert len(data) == 20 == p.MOTION_SIZE
    assert data[0:2] == b"SB"
    assert data[2] == 1
    assert data[3] == 1  # LASER_ACTIVE
    assert data[4:10] == b"K7M2QX"
    assert struct.unpack("<H", data[10:12])[0] == 7
    assert struct.unpack("<f", data[12:16])[0] == pytest.approx(0.01, abs=1e-6)
    assert struct.unpack("<f", data[16:20])[0] == pytest.approx(-0.02, abs=1e-6)
    packet = p.unpack_motion(data)
    assert packet.laser_active and not packet.center


def test_motion_center_flag_and_inactive():
    data = p.pack_motion("K7M2QX", 0, 0.0, 0.0, center=True)
    packet = p.unpack_motion(data)
    assert packet.center and packet.laser_active
    inactive = p.pack_motion("K7M2QX", 0, 0, 0, laser_active=False)
    assert not p.unpack_motion(inactive).laser_active


def test_validate_motion_token_source_and_state():
    data = p.pack_motion("K7M2QX", 1, 0.01, 0.01)
    ok = p.validate_motion(
        data, "K7M2QX", laser_active=True, source_ip="10.0.0.7", allowed_ips={"10.0.0.7"}
    )
    assert ok.dx == pytest.approx(0.01, abs=1e-6)

    with pytest.raises(p.MotionPacketError) as exc:
        p.validate_motion(data, "AAAAAA", laser_active=True, source_ip="10.0.0.7", allowed_ips={"10.0.0.7"})
    assert exc.value.code == "bad_token"

    with pytest.raises(p.MotionPacketError) as exc:
        p.validate_motion(data, "K7M2QX", laser_active=True, source_ip="10.0.0.9", allowed_ips={"10.0.0.7"})
    assert exc.value.code == "bad_source"

    with pytest.raises(p.MotionPacketError) as exc:
        p.validate_motion(data, "K7M2QX", laser_active=False, source_ip="10.0.0.7", allowed_ips={"10.0.0.7"})
    assert exc.value.code == "inactive"


def test_validate_motion_clamps_large_deltas():
    data = p.pack_motion("K7M2QX", 2, 5.0, -5.0)
    packet = p.validate_motion(
        data, "K7M2QX", laser_active=True, source_ip="1.2.3.4", allowed_ips={"1.2.3.4"}, max_delta=0.35
    )
    assert packet.dx == pytest.approx(0.35)
    assert packet.dy == pytest.approx(-0.35)


def test_motion_rejects_corrupt_packets():
    valid = p.pack_motion("K7M2QX", 1, 0.0, 0.0)
    with pytest.raises(p.MotionPacketError) as exc:
        p.unpack_motion(valid[:-1])
    assert exc.value.code == "bad_len"
    with pytest.raises(p.MotionPacketError) as exc:
        p.unpack_motion(b"XX" + valid[2:])
    assert exc.value.code == "bad_magic"
    with pytest.raises(p.MotionPacketError) as exc:
        p.unpack_motion(valid[:2] + b"\x09" + valid[3:])
    assert exc.value.code == "bad_version"
    with pytest.raises(p.MotionPacketError) as exc:
        p.unpack_motion(valid[:3] + b"\x80" + valid[4:])
    assert exc.value.code == "bad_flags"
    nan = p.MOTION_STRUCT.pack(b"SB", 1, 1, b"K7M2QX", 1, math.nan, 0.0)
    with pytest.raises(p.MotionPacketError) as exc:
        p.unpack_motion(nan)
    assert exc.value.code == "bad_values"
