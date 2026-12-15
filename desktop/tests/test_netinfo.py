from __future__ import annotations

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
