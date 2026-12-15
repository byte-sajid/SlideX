from __future__ import annotations

import pytest
from slidex.core.laser import Bounds, LaserState

BOUNDS = Bounds(0, 0, 1920, 1080)


class Clock:
    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture()
def clock() -> Clock:
    return Clock()


@pytest.fixture()
def laser(clock: Clock) -> LaserState:
    return LaserState(BOUNDS, gain_px_per_rad=900.0, smoothing=0.45, auto_hide_ms=1000, clock=clock)


def test_starts_hidden_and_centered(laser: LaserState):
    assert not laser.active and not laser.visible
    assert laser.tick().visible is False
    laser.laser_on()
    frame = laser.tick()
    assert frame.visible
    assert frame.x == pytest.approx(960.0)
    assert frame.y == pytest.approx(540.0)


def test_motion_moves_right_and_up(laser: LaserState, clock: Clock):
    laser.laser_on()
    clock.advance(0.02)
    assert laser.apply_motion(0.1, 0.0, seq=1)
    frame = laser.tick()
    assert frame.x > 960.0
    clock.advance(0.02)
    assert laser.apply_motion(0.0, 0.1, seq=2)
    frame = laser.tick()
    assert frame.y < 540.0  # +dy = up


def test_invert_flags(clock: Clock):
    laser = LaserState(BOUNDS, invert_x=True, invert_y=True, clock=clock)
    laser.laser_on()
    clock.advance(0.02)
    laser.apply_motion(0.1, 0.1, seq=1)
    frame = laser.tick()
    assert frame.x < 960.0
    assert frame.y > 540.0


def test_clamped_to_bounds(laser: LaserState, clock: Clock):
    laser.laser_on()
    for seq in range(1, 50):
        clock.advance(0.02)
        laser.apply_motion(0.35, 0.0, seq=seq % 65536)
        laser.tick()
    frame = laser.tick()
    assert frame.x <= 1919.0
    assert frame.x >= 0.0


def test_ignores_motion_when_off(laser: LaserState):
    assert laser.apply_motion(0.1, 0.1) is False
    assert laser.stats().ignored == 1


def test_duplicate_sequence_dropped(laser: LaserState, clock: Clock):
    laser.laser_on()
    clock.advance(0.02)
    assert laser.apply_motion(0.01, 0.0, seq=5)
    assert laser.apply_motion(0.01, 0.0, seq=5) is False
    assert laser.stats().packets == 1


def test_non_finite_rejected(laser: LaserState):
    laser.laser_on()
    assert laser.apply_motion(float("nan"), 0.0, seq=1) is False
    assert laser.apply_motion(0.0, float("inf"), seq=2) is False


def test_delta_is_clamped(laser: LaserState, clock: Clock):
    laser.laser_on()
    clock.advance(0.02)
    laser.apply_motion(10.0, 0.0, seq=1)
    for _ in range(60):
        clock.advance(0.016)
        frame = laser.tick()
    # 0.35 rad * 900 px/rad = 315 px maximum displacement
    assert frame.x == pytest.approx(960.0 + 315.0, abs=1.0)


def test_auto_hide_after_inactivity_then_revive(laser: LaserState, clock: Clock):
    laser.laser_on()
    assert laser.tick().visible
    clock.advance(1.5)
    assert laser.tick().visible is False
    clock.advance(0.01)
    laser.apply_motion(0.01, 0.0, seq=1)
    assert laser.tick().visible is True


def test_laser_off_hides_immediately(laser: LaserState):
    laser.laser_on()
    assert laser.tick().visible
    laser.laser_off()
    assert laser.tick().visible is False
    assert not laser.active


def test_interpolation_converges(laser: LaserState, clock: Clock):
    laser.laser_on()
    clock.advance(0.02)
    laser.apply_motion(0.2, 0.0, seq=1)
    first = laser.tick()
    for _ in range(60):
        clock.advance(0.016)
        last = laser.tick()
    assert last.x > first.x
    assert last.x == pytest.approx(960.0 + 0.2 * 900.0, abs=1.0)


def test_center_and_bounds_change(laser: LaserState, clock: Clock):
    laser.laser_on()
    clock.advance(0.02)
    laser.apply_motion(0.2, 0.2, seq=1)
    laser.tick()
    laser.recenter()
    frame = laser.tick()
    assert frame.x == pytest.approx(960.0)
    assert frame.y == pytest.approx(540.0)

    laser.apply_motion(-0.3, 0.0, seq=2)
    laser.set_bounds(Bounds(1920, 0, 1280, 720))
    frame = laser.tick()
    assert 1920 <= frame.x <= 3199
    laser.recenter()
    assert laser.tick().x == pytest.approx(1920 + 640.0)


def test_snapshot_shape(laser: LaserState):
    snap = laser.snapshot()
    assert set(snap) == {
        "active",
        "visible",
        "x",
        "y",
        "packets",
        "ignored",
        "apply_to_paint_ms",
        "apply_to_paint_avg_ms",
        "apply_to_paint_max_ms",
    }
    assert snap["active"] is False


def test_apply_to_paint_latency_is_measured(laser: LaserState, clock: Clock):
    laser.laser_on()
    laser.tick()
    clock.advance(0.02)
    assert laser.apply_motion(0.1, 0.0, seq=1) is True
    clock.advance(0.008)
    laser.tick()
    snap = laser.snapshot()
    assert snap["apply_to_paint_ms"] == pytest.approx(8.0, abs=0.01)
    assert snap["apply_to_paint_avg_ms"] == pytest.approx(8.0, abs=0.01)
    assert snap["apply_to_paint_max_ms"] == pytest.approx(8.0, abs=0.01)

    clock.advance(0.016)
    laser.apply_motion(0.1, 0.0, seq=2)
    clock.advance(0.020)
    laser.tick()
    snap = laser.snapshot()
    assert snap["apply_to_paint_ms"] == pytest.approx(20.0, abs=0.01)
    assert snap["apply_to_paint_avg_ms"] == pytest.approx(14.0, abs=0.01)
    assert snap["apply_to_paint_max_ms"] == pytest.approx(20.0, abs=0.01)
