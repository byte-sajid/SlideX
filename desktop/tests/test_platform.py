"""Platform-specific behaviour: config location, input backend selection, icons."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest
from slidex import config as config_module
from slidex.input import backend as backend_module
from slidex.input import pynput_backend


def test_config_dir_is_app_support_on_macos(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("SLIDEX_CONFIG_DIR", raising=False)

    path = config_module.config_dir()

    assert path == tmp_path / "Library" / "Application Support" / "SlideX"
    assert path.is_dir()


def test_config_dir_override_wins_on_macos(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("SLIDEX_CONFIG_DIR", str(tmp_path / "custom"))

    assert config_module.config_dir() == tmp_path / "custom"


def test_config_dir_stays_xdg_on_linux(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.delenv("SLIDEX_CONFIG_DIR", raising=False)

    assert config_module.config_dir() == tmp_path / "xdg" / "slidex"


@pytest.mark.parametrize(
    ("platform", "expected"),
    [("darwin", "pynput (Quartz CGEvent)"), ("win32", "pynput (Win32 SendInput)"), ("linux", "pynput (XTEST)")],
)
def test_backend_detail_per_platform(monkeypatch, platform, expected):
    monkeypatch.setattr(sys, "platform", platform)
    assert pynput_backend._detail_for_platform() == expected


def test_display_check_only_gates_linux(monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("XDG_SESSION_TYPE", raising=False)

    monkeypatch.setattr(sys, "platform", "linux")
    assert pynput_backend.session_display_error()

    for platform in ("darwin", "win32"):
        monkeypatch.setattr(sys, "platform", platform)
        assert pynput_backend.session_display_error() is None


def test_available_backends_includes_pynput_on_macos(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setitem(sys.modules, "pynput", type(sys)("pynput"))

    assert "pynput" in backend_module.available_backends()


def _icns_entries(path: Path) -> dict[str, bytes]:
    data = path.read_bytes()
    assert data[:4] == b"icns"
    (total,) = struct.unpack(">I", data[4:8])
    assert total == len(data)

    entries: dict[str, bytes] = {}
    offset = 8
    while offset < total:
        kind = data[offset : offset + 4].decode("ascii")
        (length,) = struct.unpack(">I", data[offset + 4 : offset + 8])
        assert length > 8
        payload = data[offset + 8 : offset + length]
        assert payload[:8] == b"\x89PNG\r\n\x1a\n"
        entries[kind] = payload
        offset += length
    assert offset == total
    return entries


def test_committed_macos_icon_is_valid():
    path = Path(__file__).resolve().parents[1] / "slidex" / "assets" / "slidex.icns"
    entries = _icns_entries(path)

    # 128, 256, 512 and 1024 px variants; the .app needs at least these.
    assert {"ic07", "ic08", "ic09", "ic10"} <= set(entries)
