from __future__ import annotations

import types

from slidex.net import netinfo
from slidex.net.netinfo import (
    HOTSPOT_PREFIXES,
    InterfaceInfo,
    rank_interfaces,
)


def test_ranking_prefers_hotspot_over_lan():
    interfaces = [
        InterfaceInfo("wlan0", "192.168.1.42"),
        InterfaceInfo("enp3s0", "192.168.43.117"),
        InterfaceInfo("docker0", "172.17.0.1"),
    ]
    ranked = rank_interfaces(interfaces, default_ip="192.168.1.42")
    assert [item.ip for item in ranked] == ["192.168.43.117", "192.168.1.42", "172.17.0.1"]
    assert ranked[0].is_hotspot
    assert ranked[1].is_default


def test_ranking_penalises_virtual_interfaces():
    interfaces = [
        InterfaceInfo("veth1234", "10.0.0.9"),
        InterfaceInfo("wlan0", "10.0.0.8"),
    ]
    ranked = rank_interfaces(interfaces, default_ip="10.0.0.8")
    assert ranked[0].name == "wlan0"


def test_ranking_penalises_link_local():
    interfaces = [InterfaceInfo("usb0", "169.254.10.10"), InterfaceInfo("wlan0", "192.168.0.5")]
    ranked = rank_interfaces(interfaces, default_ip=None)
    assert ranked[0].ip == "192.168.0.5"
    assert ranked[-1].ip == "169.254.10.10"


def test_ranking_handles_empty_and_unknown_route():
    assert rank_interfaces([], default_ip=None) == []


def test_hotspot_prefix_contract_matches_doc():
    assert "192.168.43." in HOTSPOT_PREFIXES
    assert "172.20.10." in HOTSPOT_PREFIXES
    assert InterfaceInfo("wlan0", "192.168.43.2").is_hotspot is True
    assert InterfaceInfo("wlan0", "192.168.1.2").is_hotspot is False


def test_label_mentions_network_kind():
    label = InterfaceInfo("wlan0", "192.168.43.2").label
    assert "192.168.43.2" in label and "hotspot" in label
    assert "default route" in InterfaceInfo("eth0", "192.168.1.5", is_default=True).label


def test_firewall_hints_cover_linux():
    from slidex.net.netinfo import firewall_hints

    hints = firewall_hints(8765, 8766, platform="linux")
    assert "8765/tcp" in hints["linux_ufw"]
    assert "8766/udp" in hints["linux_ufw"]
    assert "8765/tcp" in hints["linux_firewalld"]
    assert "windows_netsh" not in hints


def test_firewall_hints_cover_windows():
    from slidex.net.netinfo import firewall_hints

    hints = firewall_hints(8765, 8766, platform="win32")
    assert "localport=8765" in hints["windows_netsh"]
    assert "localport=8766" in hints["windows_netsh"]
    assert "linux_ufw" not in hints


def test_windows_helper_commands_cannot_open_a_console(monkeypatch):
    """A GUI process running ipconfig must ask Windows not to show a console.

    Regression: the window refreshed interfaces every 3 s, so a black terminal
    flashed on screen and the GUI thread stalled while ipconfig ran.
    """
    captured: dict[str, object] = {}

    def fake_run(cmd, **kwargs):  # noqa: ANN001, ANN003 - mirror subprocess.run
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return types.SimpleNamespace(stdout="IPv4 Address. . . . . . . : 192.168.1.7\n")

    monkeypatch.setattr(netinfo.sys, "platform", "win32")
    monkeypatch.setattr(netinfo.subprocess, "run", fake_run)
    monkeypatch.setattr(netinfo.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)

    entries = netinfo._from_ipconfig()

    kwargs = captured["kwargs"]
    assert kwargs["creationflags"] == 0x08000000
    assert [entry.ip for entry in entries] == ["192.168.1.7"]


def test_windows_prefers_psutil_over_ipconfig(monkeypatch):
    """psutil never spawns a process, so ipconfig must not run alongside it."""
    monkeypatch.setattr(netinfo.sys, "platform", "win32")
    monkeypatch.setattr(netinfo, "_from_psutil", lambda: [InterfaceInfo("Wi-Fi", "192.168.1.20")])
    monkeypatch.setattr(netinfo, "_from_hostname", list)
    monkeypatch.setattr(netinfo, "_probe_route_ips", list)

    calls: list[str] = []
    monkeypatch.setattr(
        netinfo, "_from_ipconfig", lambda: calls.append("ipconfig") or []
    )

    entries = netinfo._enumerate()

    assert calls == []
    assert [entry.ip for entry in entries] == ["192.168.1.20"]


def test_windows_falls_back_to_ipconfig_without_psutil(monkeypatch):
    monkeypatch.setattr(netinfo.sys, "platform", "win32")
    monkeypatch.setattr(netinfo, "_from_psutil", list)
    monkeypatch.setattr(netinfo, "_from_hostname", list)
    monkeypatch.setattr(netinfo, "_probe_route_ips", list)
    monkeypatch.setattr(
        netinfo, "_from_ipconfig", lambda: [InterfaceInfo("Ethernet", "10.0.0.5")]
    )

    entries = netinfo._enumerate()

    assert [entry.ip for entry in entries] == ["10.0.0.5"]


def test_run_quiet_returns_empty_string_when_helper_is_missing(monkeypatch):
    def boom(*_args, **_kwargs):
        raise OSError("not found")

    monkeypatch.setattr(netinfo.subprocess, "run", boom)
    assert netinfo._run_quiet(["definitely-not-a-real-binary"], timeout=0.1) == ""
