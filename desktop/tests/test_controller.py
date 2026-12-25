"""Controller-level safety checks: no stray keys or dots after teardown."""

from __future__ import annotations

import pytest
from slidex.config import Config
from slidex.core.laser import Bounds
from slidex.core.session import ClientInfo
from slidex.input.backend import InputBackend

TOKEN = "K7M2QX"


class RecordingBackend(InputBackend):
    name = "recording"
    detail = "test backend"

    def __init__(self, available: bool = True) -> None:
        self.pressed: list[str] = []
        self._available = available
        self.closed = False

    @property
    def available(self) -> bool:
        return self._available

    def press(self, key: str) -> None:
        self.pressed.append(key)

    def close(self) -> None:
        self.closed = True


@pytest.fixture()
def make_controller():
    created = []

    def factory(available: bool = True):
        from slidex.core.controller import Controller

        backend = RecordingBackend(available=available)
        config = Config(tcp_port=0, udp_port=0, discovery_enabled=False, bind_address="127.0.0.1")
        controller = Controller(config, backend=backend, bounds=Bounds(0, 0, 1920, 1080))
        controller.tokens._token = TOKEN
        controller.start()
        created.append(controller)
        return controller

    yield factory
    for controller in created:
        controller.stop()
        controller.tcp.stop()
        controller.udp.stop()


def test_laser_off_when_last_client_disconnects(make_controller):
    controller = make_controller()
    controller.registry.add(
        ClientInfo(
            ip="127.0.0.1",
            device="Pixel",
            app_version="1.0",
            session="s1",
            connected_at=0.0,
            last_seen=0.0,
        )
    )
    assert controller.execute("laser_on")[0] is True
    assert controller.laser.active is True

    controller.registry.remove_session("127.0.0.1", "s1")
    controller._on_client_disconnected("127.0.0.1")
    assert controller.laser.active is False
    assert controller.laser.visible is False


def test_laser_stays_on_when_another_client_remains(make_controller):
    controller = make_controller()
    for ip in ("127.0.0.1", "127.0.0.2"):
        controller.registry.add(
            ClientInfo(
                ip=ip,
                device="Pixel",
                app_version="1.0",
                session=ip,
                connected_at=0.0,
                last_seen=0.0,
            )
        )
    controller.execute("laser_on")
    controller.registry.remove_session("127.0.0.1", "127.0.0.1")
    controller._on_client_disconnected("127.0.0.1")
    assert controller.laser.active is True


def test_quit_while_laser_active_hides_dot(make_controller):
    controller = make_controller()
    controller.execute("laser_on")
    controller.stop()
    assert controller.laser.active is False
    assert controller.laser.visible is False


def test_quit_while_black_screen_sends_escape(make_controller):
    controller = make_controller()
    assert controller.execute("black") == (True, None)
    assert controller.backend.pressed == ["b"]
    controller.stop()
    assert controller.backend.pressed == ["b", "escape"]


def test_quit_does_not_send_escape_when_not_black(make_controller):
    controller = make_controller()
    controller.execute("next")
    controller.stop()
    assert controller.backend.pressed == ["right"]


def test_unavailable_backend_returns_code_and_sends_nothing(make_controller):
    controller = make_controller(available=False)
    ok, code = controller.execute("next")
    assert ok is False and code == "injection_unavailable"
    assert controller.backend.pressed == []


def test_diagnostics_expose_firewall_hints(make_controller):
    controller = make_controller()
    diagnostics = controller.diagnostics()
    assert diagnostics["bind_local_only"] is True  # fixture binds 127.0.0.1
    assert "firewall" in diagnostics
    assert diagnostics["firewall"]


def test_static_diagnostics_work_without_starting_servers(make_controller):
    """`--diagnose` must explain connectivity even when the ports are busy."""
    controller = make_controller()
    static = controller.static_diagnostics()
    assert static["bind_local_only"] is True
    assert "tcp_listening" not in static
    for key in ("bind", "backend", "interfaces", "best_ip", "firewall"):
        assert key in static, key
    controller.stop()


def test_remote_laser_settings_are_sanitized_and_saved(make_controller):
    controller = make_controller()
    controller.config.save = lambda *args, **kwargs: None
    observed = []
    controller.laser_settings_changed.connect(observed.append)

    controller._on_remote_settings("127.0.0.2", {
        "core_px": 12,
        "glow_px": 48,
        "color": "#12AB34",
        "opacity": 0.8,
    })

    assert controller.config.laser.core_px == 12
    assert controller.config.laser.glow_px == 48
    assert controller.config.laser.color == "#12AB34"
    assert controller.config.laser.opacity == 0.8
    assert observed and observed[-1] == controller.config.laser


def test_remote_laser_settings_keep_existing_values_for_invalid_color(make_controller):
    controller = make_controller()
    controller.config.save = lambda *args, **kwargs: None
    controller._on_remote_settings("127.0.0.2", {"color": "not-a-color", "core_px": 999})
    assert controller.config.laser.color == "#FF2A2A"
    assert controller.config.laser.core_px == 40
