"""Local IPv4 discovery and hotspot-aware ranking.

The PC can be on a normal Wi-Fi LAN *or* on the phone's hotspot, where the phone
usually cannot reach the PC through the internet-facing interface. Ranking puts
hotspot subnets first so the QR code carries an address the phone can route to.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, replace

log = logging.getLogger(__name__)

SNAPSHOT_TTL_S = 2.0
_PROBE_TIMEOUT_S = 0.25

#: Gateways seen on phone hotspots (Android USB/Wi-Fi tethering, iPhone, Windows
#: Mobile Hotspot, GNOME/NetworkManager shared connections).
HOTSPOT_GATEWAYS = (
    "192.168.43.1",  # Android Wi-Fi hotspot
    "192.168.42.1",  # Android USB tethering
    "192.168.44.1",
    "192.168.137.1",  # Windows Mobile Hotspot
    "172.20.10.1",  # iPhone personal hotspot
    "10.42.0.1",  # GNOME / NetworkManager shared
    "192.168.49.1",
)

HOTSPOT_PREFIXES = (
    "192.168.42.",
    "192.168.43.",
    "192.168.44.",
    "192.168.137.",
    "172.20.10.",
    "10.42.0.",
    "192.168.49.",
)

VIRTUAL_IFACE_HINTS = (
    "docker",
    "br-",
    "veth",
    "virbr",
    "vmnet",
    "vboxnet",
    "tun",
    "tap",
    "wg",
    "tailscale",
    "zt",
    "lxc",
    "cni",
    "flannel",
    "kube",
    "utun",
    "ham",
)

_IFACE_PROBE_TARGETS = ("1.1.1.1", "8.8.8.8", *HOTSPOT_GATEWAYS)


@dataclass(frozen=True)
class InterfaceInfo:
    name: str
    ip: str
    is_default: bool = False
    score: int = 0

    @property
    def is_hotspot(self) -> bool:
        return self.ip.startswith(HOTSPOT_PREFIXES)

    @property
    def label(self) -> str:
        tags = []
        if self.is_hotspot:
            tags.append("hotspot")
        if self.is_default:
            tags.append("default route")
        suffix = f" ({', '.join(tags)})" if tags else ""
        return f"{self.name} — {self.ip}{suffix}"


def _usable(ip: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(ip)
    except ipaddress.AddressValueError:
        return False
    return not (addr.is_loopback or addr.is_multicast or addr.is_unspecified or addr.is_link_local)


def _local_ip_for(target: str) -> str | None:
    """Local address that would route to ``target`` (no packets are sent)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(_PROBE_TIMEOUT_S)
        sock.connect((target, 9))
        ip = sock.getsockname()[0]
        return ip if _usable(ip) else None
    except OSError:
        return None
    finally:
        sock.close()


def default_route_ip() -> str | None:
    return _local_ip_for("1.1.1.1")


def _from_psutil() -> list[InterfaceInfo]:
    try:
        import psutil  # type: ignore[import-not-found]
    except Exception:  # pragma: no cover - optional dependency
        return []
    try:
        stats = psutil.net_if_stats()
        result: list[InterfaceInfo] = []
        for name, addrs in psutil.net_if_addrs().items():
            stat = stats.get(name)
            if stat is not None and not stat.isup:
                continue
            for addr in addrs:
                if addr.family != socket.AF_INET:
                    continue
                if _usable(addr.address):
                    result.append(InterfaceInfo(name=name, ip=addr.address))
        return result
    except Exception as exc:  # pragma: no cover - defensive
        log.debug("psutil interface enumeration failed: %s", exc)
        return []


def _quiet_console_kwargs() -> dict[str, object]:
    """Extra ``subprocess`` arguments that keep helper tools invisible on Windows.

    The desktop app is a GUI (``console=False``) process. Windows allocates a
    brand-new console window for every console program a GUI process starts,
    even when stdout/stderr are redirected — so ``ipconfig`` would flash a black
    terminal every time the interface list refreshes. ``CREATE_NO_WINDOW``
    prevents that; ``STARTUPINFO``/``SW_HIDE`` covers older launchers.
    """
    if sys.platform != "win32":
        return {}
    kwargs: dict[str, object] = {}
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if creation_flags:
        kwargs["creationflags"] = creation_flags
    startup_info_cls = getattr(subprocess, "STARTUPINFO", None)
    if startup_info_cls is not None:  # pragma: no cover - Windows only
        info = startup_info_cls()
        info.dwFlags |= getattr(subprocess, "STARTF_USESHOWWINDOW", 1)
        info.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
        kwargs["startupinfo"] = info
    return kwargs


def _run_quiet(cmd: list[str], *, timeout: float, encoding: str | None = None) -> str:
    """Run a short helper command and return stdout, or ``""`` when it fails."""
    extra: dict[str, object] = {"encoding": encoding} if encoding else {}
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            **extra,
            **_quiet_console_kwargs(),
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        log.debug("%s failed: %s", cmd[0], exc)
        return ""


def _from_ip_command() -> list[InterfaceInfo]:
    """Linux: parse ``ip -4 -o addr show``."""
    out = _run_quiet(["ip", "-4", "-o", "addr", "show"], timeout=1.5)
    if not out:
        return []
    result: list[InterfaceInfo] = []
    for line in out.splitlines():
        match = re.match(r"^\d+:\s+([^:\s]+)(?:@[^:\s]+)?\s+inet\s+(\d+\.\d+\.\d+\.\d+)", line)
        if match and _usable(match.group(2)):
            result.append(InterfaceInfo(name=match.group(1), ip=match.group(2)))
    return result


def _from_ifconfig() -> list[InterfaceInfo]:
    """POSIX fallback: parse ``ifconfig`` output (BSD and old Linux)."""
    out = _run_quiet(["ifconfig"], timeout=1.5)
    if not out:
        return []
    result: list[InterfaceInfo] = []
    current = ""
    for line in out.splitlines():
        if line and not line[0].isspace():
            current = line.split(":", 1)[0].strip()
        match = re.search(r"inet (?:addr:)?(\d+\.\d+\.\d+\.\d+)", line)
        if match and _usable(match.group(1)):
            result.append(InterfaceInfo(name=current or "iface", ip=match.group(1)))
    return result


def _from_ipconfig() -> list[InterfaceInfo]:
    """Windows: parse ``ipconfig`` (locale tolerant enough for IPv4 lines)."""
    out = _run_quiet(["ipconfig"], timeout=3.0, encoding="oem")
    if not out:
        return []
    result: list[InterfaceInfo] = []
    current = ""
    for line in out.splitlines():
        stripped = line.strip()
        if stripped.endswith(":") and "IPv4" not in stripped:
            current = stripped.rstrip(":").strip()
        match = re.search(r"IPv4[^:]*:\s*(\d+\.\d+\.\d+\.\d+)", stripped, re.IGNORECASE)
        if match and _usable(match.group(1)):
            result.append(InterfaceInfo(name=current or "adapter", ip=match.group(1)))
    return result


def _from_hostname() -> list[InterfaceInfo]:
    result: list[InterfaceInfo] = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return result
    for info in infos:
        ip = info[4][0]
        if _usable(ip):
            result.append(InterfaceInfo(name="hostname", ip=ip))
    return result


def _probe_route_ips() -> list[InterfaceInfo]:
    result: list[InterfaceInfo] = []
    for target in _IFACE_PROBE_TARGETS:
        ip = _local_ip_for(target)
        if ip:
            result.append(InterfaceInfo(name=f"route:{target}", ip=ip))
    return result


def _enumerate() -> list[InterfaceInfo]:
    found: list[InterfaceInfo] = []
    found.extend(_from_psutil())
    if sys.platform == "win32":
        # psutil answers instantly and never spawns a process; ipconfig is only
        # the fallback for frozen builds where psutil is unavailable.
        if not found:
            found.extend(_from_ipconfig())
    elif sys.platform.startswith("linux"):
        found.extend(_from_ip_command())
        if not found:
            found.extend(_from_ifconfig())
    else:
        found.extend(_from_ifconfig())
    found.extend(_from_hostname())
    found.extend(_probe_route_ips())

    best_name_by_ip: dict[str, str] = {}
    for iface in found:
        if not iface.name.startswith(("route:", "hostname")):
            best_name_by_ip.setdefault(iface.ip, iface.name)

    deduped: dict[str, InterfaceInfo] = {}
    for iface in found:
        name = best_name_by_ip.get(iface.ip, iface.name)
        if iface.ip not in deduped or deduped[iface.ip].name.startswith(("route:", "hostname")):
            deduped[iface.ip] = InterfaceInfo(name=name, ip=iface.ip)
    return list(deduped.values())


_cache: tuple[float, list[InterfaceInfo]] = (0.0, [])


def list_interfaces(*, force: bool = False) -> list[InterfaceInfo]:
    """Return all usable IPv4 interfaces, cached briefly."""
    global _cache
    now = time.monotonic()
    if not force and now - _cache[0] < SNAPSHOT_TTL_S:
        return list(_cache[1])
    ifaces = _enumerate()
    _cache = (now, ifaces)
    return list(ifaces)


def _interface_score(iface: InterfaceInfo, default_ip: str | None) -> int:
    score = 0
    name = iface.name.lower()
    if any(hint in name for hint in VIRTUAL_IFACE_HINTS) or name.startswith(("route:", "hostname")):
        score -= 25
    if iface.ip.startswith(HOTSPOT_PREFIXES):
        score += 100
    if iface.ip.startswith("192.168."):
        score += 60
    elif iface.ip.startswith("10."):
        score += 45
    elif iface.ip.startswith("172."):
        try:
            second = int(iface.ip.split(".")[1])
        except (IndexError, ValueError):
            second = 0
        score += 45 if 16 <= second <= 31 else 5
    elif iface.ip.startswith("169.254."):
        score -= 100
    else:
        score += 10
    if default_ip and iface.ip == default_ip:
        score += 40
    return score


def rank_interfaces(
    interfaces: list[InterfaceInfo], default_ip: str | None = None
) -> list[InterfaceInfo]:
    """Return interfaces sorted best-first with their computed score."""
    default_ip = default_ip or _local_ip_for("1.1.1.1")
    scored = [
        replace(iface, is_default=(iface.ip == default_ip), score=_interface_score(iface, default_ip))
        for iface in interfaces
    ]
    scored.sort(key=lambda item: (-item.score, item.name, item.ip))
    return scored


def snapshot() -> tuple[list[InterfaceInfo], str | None]:
    """Ranked interfaces plus the default-route IP (which may be None offline)."""
    default_ip = default_route_ip()
    return rank_interfaces(list_interfaces(), default_ip), default_ip


def best_ip(preferred: str | None = None) -> str | None:
    """Pick the address that should go into the QR code."""
    ranked, _ = snapshot()
    if preferred:
        for iface in ranked:
            if iface.ip == preferred:
                return iface.ip
    return ranked[0].ip if ranked else None


def display_hostname() -> str:
    try:
        return socket.gethostname() or "slidex-desktop"
    except OSError:  # pragma: no cover
        return "slidex-desktop"


def firewall_hints(tcp_port: int, udp_port: int, *, platform: str | None = None) -> dict[str, str]:
    """Ready-to-paste commands for the two firewalls that block LAN pairing most."""
    name = platform or sys.platform
    if name == "win32":
        return {
            "windows_netsh": (
                f'netsh advfirewall firewall add rule name="SlideX TCP" dir=in action=allow '
                f"protocol=TCP localport={tcp_port} && "
                f'netsh advfirewall firewall add rule name="SlideX UDP" dir=in action=allow '
                f"protocol=UDP localport={udp_port}"
            ),
            "windows_note": "Run in an elevated Command Prompt the first time; Windows may prompt instead.",
        }
    return {
        "linux_ufw": (
            f"sudo ufw allow {tcp_port}/tcp && sudo ufw allow {udp_port}/udp"
        ),
        "linux_firewalld": (
            f"sudo firewall-cmd --add-port={tcp_port}/tcp --add-port={udp_port}/udp && "
            "sudo firewall-cmd --runtime-to-permanent"
        ),
        "linux_note": (
            "Only needed if ufw/firewalld is enabled; the app works without opening anything "
            "on a default Linux desktop."
        ),
    }
