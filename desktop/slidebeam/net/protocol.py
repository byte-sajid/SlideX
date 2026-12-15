"""Wire protocol primitives shared by the TCP and UDP transports.

Implements docs/PROTOCOL.md: pairing URI grammar, NDJSON framing for the control
channel and the fixed 20-byte motion packet for the UDP channel.
"""

from __future__ import annotations

import hmac
import ipaddress
import json
import math
import re
import secrets
import struct
from dataclasses import dataclass, replace
from enum import IntFlag

PROTOCOL_VERSION = 1
PAIRING_SCHEME = "slidebeam"

MAX_FRAME_BYTES = 8192
MAX_MOTION_DELTA_RAD = 0.35

TOKEN_LENGTH = 6
TOKEN_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
TOKEN_RE = re.compile(r"^[2-9A-HJKMNP-Z]{6}$")

#: Actions accepted by the desktop. ``stop`` is an alias of ``exit``.
ACTIONS = (
    "next",
    "prev",
    "start",
    "exit",
    "black",
    "laser_on",
    "laser_off",
    "recenter",
    "stop",
)

#: Actions that map to a physical key press.
KEYBOARD_ACTIONS: dict[str, str] = {
    "next": "right",
    "prev": "left",
    "start": "f5",
    "exit": "escape",
    "black": "b",
    "stop": "escape",
}

LASER_ACTIONS = frozenset({"laser_on", "laser_off", "recenter"})


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #
class ProtocolError(Exception):
    """A frame violated the control-channel protocol."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class PairingUriError(ValueError):
    """The pairing URI could not be parsed."""


class MotionPacketError(ValueError):
    """A UDP datagram was malformed, unauthorised or out of session."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# --------------------------------------------------------------------------- #
# Tokens
# --------------------------------------------------------------------------- #
def make_token(length: int = TOKEN_LENGTH) -> str:
    """Return a fresh random session token from the unambiguous alphabet."""
    if length != TOKEN_LENGTH:
        raise ValueError("v1 tokens are exactly 6 characters")
    return "".join(secrets.choice(TOKEN_ALPHABET) for _ in range(length))


def is_valid_token(token: object) -> bool:
    return isinstance(token, str) and bool(TOKEN_RE.match(token))


def token_bytes(token: str) -> bytes:
    """Encode a token for the UDP packet (always 6 bytes in v1)."""
    if not is_valid_token(token):
        raise ValueError("invalid token")
    return token.encode("ascii")


# --------------------------------------------------------------------------- #
# Pairing URI
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PairingUri:
    ip: str
    tcp_port: int
    udp_port: int
    token: str

    def __str__(self) -> str:
        return f"{PAIRING_SCHEME}://{self.ip}:{self.tcp_port}:{self.udp_port}:{self.token}"

    def to_dict(self) -> dict[str, object]:
        return {
            "ip": self.ip,
            "tcp_port": self.tcp_port,
            "udp_port": self.udp_port,
            "token": self.token,
        }


def build_pairing_uri(ip: str, tcp_port: int, udp_port: int, token: str) -> str:
    """Validate the parts and return the canonical pairing URI."""
    if not is_valid_token(token):
        raise PairingUriError("invalid token")
    try:
        addr = ipaddress.IPv4Address(ip)
    except ipaddress.AddressValueError as exc:
        raise PairingUriError(f"invalid IPv4 address: {ip!r}") from exc
    if addr.is_loopback or addr.is_multicast or addr.is_unspecified:
        raise PairingUriError(f"unusable address for pairing: {ip}")
    for name, port in (("tcp_port", tcp_port), ("udp_port", udp_port)):
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise PairingUriError(f"invalid {name}: {port!r}")
    if tcp_port == udp_port:
        raise PairingUriError("tcp and udp ports must differ")
    return str(PairingUri(str(addr), tcp_port, udp_port, token))


def parse_pairing_uri(text: str) -> PairingUri:
    """Parse ``slidebeam://<ip>:<tcp>:<udp>:<token>`` following PROTOCOL.md §1."""
    if not isinstance(text, str):
        raise PairingUriError("pairing payload must be text")
    raw = text.strip()
    if not raw.lower().startswith(PAIRING_SCHEME + "://"):
        raise PairingUriError("missing slidebeam:// scheme")
    body = raw[len(PAIRING_SCHEME) + 3 :]
    if not body or any(ch.isspace() for ch in body):
        raise PairingUriError("empty or whitespace-containing payload")
    if body.endswith("/") or "?" in body or "#" in body:
        raise PairingUriError("unexpected URI suffix")
    parts = body.split(":")
    if len(parts) != 4:
        raise PairingUriError("expected ip:tcp:udp:token")
    ip_text, tcp_text, udp_text, token_text = parts
    if not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", ip_text):
        raise PairingUriError("invalid IPv4 literal")
    if any(len(part) > 1 and part.startswith("0") for part in ip_text.split(".")):
        raise PairingUriError("IPv4 octets must not have leading zeros")
    try:
        addr = ipaddress.IPv4Address(ip_text)
    except ipaddress.AddressValueError as exc:
        raise PairingUriError(f"invalid IPv4 address: {ip_text!r}") from exc
    if addr.is_loopback or addr.is_multicast or addr.is_unspecified:
        raise PairingUriError(f"unusable address in pairing URI: {addr}")
    if not re.fullmatch(r"\d{1,5}", tcp_text) or not re.fullmatch(r"\d{1,5}", udp_text):
        raise PairingUriError("ports must be decimal numbers")
    tcp_port, udp_port = int(tcp_text), int(udp_text)
    if not (1 <= tcp_port <= 65535 and 1 <= udp_port <= 65535):
        raise PairingUriError("port out of range")
    if tcp_port == udp_port:
        raise PairingUriError("tcp and udp ports must differ")
    token = token_text.upper()
    if not is_valid_token(token):
        raise PairingUriError("invalid session token")
    return PairingUri(str(addr), tcp_port, udp_port, token)


# --------------------------------------------------------------------------- #
# Control-channel framing
# --------------------------------------------------------------------------- #
def encode_message(payload: dict[str, object]) -> bytes:
    """Serialise one JSON frame (compact, UTF-8, LF-terminated)."""
    body = dict(payload)
    body.setdefault("v", PROTOCOL_VERSION)
    try:
        data = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError) as exc:  # pragma: no cover - programmer error
        raise ProtocolError("bad_request", f"message is not JSON serialisable: {exc}") from exc
    if len(data) + 1 > MAX_FRAME_BYTES:
        raise ProtocolError("frame_too_large", "outgoing frame exceeds 8192 bytes")
    return data + b"\n"


def decode_message(line: bytes) -> dict[str, object]:
    """Parse one frame (without the trailing LF) into a dict."""
    if len(line) > MAX_FRAME_BYTES:
        raise ProtocolError("frame_too_large", "frame exceeds 8192 bytes")
    try:
        text = line.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProtocolError("bad_request", "frame is not valid UTF-8") from exc
    stripped = text.strip()
    if not stripped:
        raise ProtocolError("bad_request", "empty frame")
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise ProtocolError("bad_request", f"invalid JSON: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise ProtocolError("bad_request", "frame must be a JSON object")
    version = payload.get("v")
    if not isinstance(version, int) or isinstance(version, bool):
        raise ProtocolError("bad_request", "missing or invalid version field 'v'")
    if version != PROTOCOL_VERSION:
        raise ProtocolError("unsupported_version", f"unsupported protocol version {version}")
    kind = payload.get("type")
    if not isinstance(kind, str) or not kind:
        raise ProtocolError("bad_request", "missing or invalid 'type'")
    return payload


def describe_action(action: str) -> str:
    """Human readable label used in the desktop UI log."""
    return {
        "next": "Next slide",
        "prev": "Previous slide",
        "start": "Start slideshow (F5)",
        "exit": "Exit slideshow (Esc)",
        "stop": "Stop slideshow (Esc)",
        "black": "Black screen (B)",
        "laser_on": "Laser on",
        "laser_off": "Laser off",
        "recenter": "Laser recenter",
    }.get(action, action)


# --------------------------------------------------------------------------- #
# UDP motion packets
# --------------------------------------------------------------------------- #
MOTION_STRUCT = struct.Struct("<2sBB6sHff")
MOTION_MAGIC = b"SB"
MOTION_SIZE = MOTION_STRUCT.size  # 20 bytes
assert MOTION_SIZE == 20


class MotionFlags(IntFlag):
    NONE = 0
    LASER_ACTIVE = 1 << 0
    CENTER = 1 << 1


@dataclass(frozen=True)
class MotionPacket:
    token: bytes
    seq: int
    dx: float
    dy: float
    flags: int = 0

    @property
    def laser_active(self) -> bool:
        return bool(self.flags & MotionFlags.LASER_ACTIVE)

    @property
    def center(self) -> bool:
        return bool(self.flags & MotionFlags.CENTER)


def pack_motion(
    token: str,
    seq: int,
    dx: float,
    dy: float,
    *,
    laser_active: bool = True,
    center: bool = False,
) -> bytes:
    """Build a 20-byte motion datagram (client side / tests)."""
    flags = int(MotionFlags.LASER_ACTIVE) if laser_active else 0
    if center:
        flags |= int(MotionFlags.CENTER)
    if not 0 <= seq <= 0xFFFF:
        raise ValueError("seq must fit in uint16")
    return MOTION_STRUCT.pack(
        MOTION_MAGIC,
        PROTOCOL_VERSION,
        flags,
        token_bytes(token),
        seq,
        float(dx),
        float(dy),
    )


def unpack_motion(data: bytes) -> MotionPacket:
    """Structurally validate a datagram. Authorisation is checked separately."""
    if len(data) != MOTION_SIZE:
        raise MotionPacketError("bad_len", f"expected {MOTION_SIZE} bytes, got {len(data)}")
    magic, version, flags, token, seq, dx, dy = MOTION_STRUCT.unpack(data)
    if magic != MOTION_MAGIC:
        raise MotionPacketError("bad_magic", "missing SB magic")
    if version != PROTOCOL_VERSION:
        raise MotionPacketError("bad_version", f"unsupported motion version {version}")
    if flags & ~0b11:
        raise MotionPacketError("bad_flags", f"reserved flag bits set: {flags:#04x}")
    if not (math.isfinite(dx) and math.isfinite(dy)):
        raise MotionPacketError("bad_values", "non-finite delta")
    if abs(dx) > 50 or abs(dy) > 50:
        raise MotionPacketError("bad_values", "delta out of physical range")
    return MotionPacket(token=token, seq=seq, dx=dx, dy=dy, flags=flags)


def validate_motion(
    data: bytes,
    expected_token: str,
    *,
    laser_active: bool,
    source_ip: str | None = None,
    allowed_ips: set[str] | None = None,
    max_delta: float = MAX_MOTION_DELTA_RAD,
) -> MotionPacket:
    """Validate a datagram in the order required by PROTOCOL.md §3.2.

    Checks structure, token, source IP (against authenticated TCP peers) and
    laser state. Deltas are clamped rather than rejected -- a slightly-too-fast
    flick should still move the dot instead of being dropped.
    """
    packet = unpack_motion(data)
    if not hmac.compare_digest(packet.token, token_bytes(expected_token)):
        raise MotionPacketError("bad_token", "motion token mismatch")
    if allowed_ips is not None and (source_ip is None or source_ip not in allowed_ips):
        raise MotionPacketError("bad_source", f"motion from unauthenticated {source_ip}")
    if not laser_active:
        raise MotionPacketError("inactive", "laser is off")
    if not packet.laser_active:
        raise MotionPacketError("inactive", "packet did not assert LASER_ACTIVE")
    return replace(
        packet,
        dx=math.copysign(min(abs(packet.dx), max_delta), packet.dx),
        dy=math.copysign(min(abs(packet.dy), max_delta), packet.dy),
    )
