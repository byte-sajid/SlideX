"""Laser dot state: gyroscope integration, clamping and render interpolation.

Pure Python (no Qt) so it can be unit-tested headlessly. The UDP receiver thread
mutates the state under a lock; the Qt render timer reads interpolated frames.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

MAX_DELTA_RAD = 0.35
MAX_TARGET_PX = 20000.0


@dataclass(frozen=True)
class Bounds:
    """Desktop geometry that the dot is allowed to occupy."""

    x: int
    y: int
    width: int
    height: int

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2.0, self.y + self.height / 2.0)

    def clamp(self, x: float, y: float) -> tuple[float, float]:
        max_x = self.x + max(0, self.width - 1)
        max_y = self.y + max(0, self.height - 1)
        return (min(max(x, float(self.x)), float(max_x)), min(max(y, float(self.y)), float(max_y)))


@dataclass(frozen=True)
class LaserFrame:
    """What the overlay should draw this tick."""

    visible: bool
    x: float
    y: float
    changed: bool


@dataclass(frozen=True)
class LaserStats:
    packets: int
    ignored: int
    last_error: str | None
    age_ms: int


class LaserState:
    """Thread-safe laser pointer model."""

    def __init__(
        self,
        bounds: Bounds,
        *,
        gain_px_per_rad: float = 900.0,
        smoothing: float = 0.45,
        auto_hide_ms: int = 1000,
        invert_x: bool = False,
        invert_y: bool = False,
        screen: str = "all",
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._bounds = bounds
        cx, cy = bounds.center
        self._target_x = cx
        self._target_y = cy
        self._render_x = cx
        self._render_y = cy
        self._active = False
        self._visible = False
        self._last_motion = 0.0
        self._last_seq: int | None = None
        self._gain = float(gain_px_per_rad)
        self._smoothing = float(smoothing)
        self._auto_hide_s = max(0.05, auto_hide_ms / 1000.0)
        self._invert_x = invert_x
        self._invert_y = invert_y
        self._screen = screen
        self._packets = 0
        self._ignored = 0
        self._last_error: str | None = None
        # Apply -> first repaint latency, sampled for diagnostics.
        self._pending_since: float | None = None
        self._latencies: deque[float] = deque(maxlen=600)
        self._latency_last = 0.0

    # -- configuration --------------------------------------------------------
    def set_bounds(self, bounds: Bounds) -> None:
        with self._lock:
            self._bounds = bounds
            cx, cy = bounds.center
            self._target_x, self._target_y = bounds.clamp(self._target_x, self._target_y)
            self._render_x, self._render_y = bounds.clamp(self._render_x, self._render_y)
            if not self._active:
                self._target_x, self._target_y = cx, cy
                self._render_x, self._render_y = cx, cy

    def configure(
        self,
        *,
        gain_px_per_rad: float | None = None,
        smoothing: float | None = None,
        auto_hide_ms: int | None = None,
        invert_x: bool | None = None,
        invert_y: bool | None = None,
        screen: str | None = None,
    ) -> None:
        with self._lock:
            if gain_px_per_rad is not None:
                self._gain = max(50.0, float(gain_px_per_rad))
            if smoothing is not None:
                self._smoothing = min(1.0, max(0.05, float(smoothing)))
            if auto_hide_ms is not None:
                self._auto_hide_s = max(0.05, auto_hide_ms / 1000.0)
            if invert_x is not None:
                self._invert_x = bool(invert_x)
            if invert_y is not None:
                self._invert_y = bool(invert_y)
            if screen is not None:
                self._screen = screen

    @property
    def selected_screen(self) -> str:
        with self._lock:
            return self._screen

    @property
    def bounds(self) -> Bounds:
        with self._lock:
            return self._bounds

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active

    @property
    def visible(self) -> bool:
        with self._lock:
            return self._visible

    # -- laser lifecycle ------------------------------------------------------
    def laser_on(self, *, recenter: bool = True) -> None:
        with self._lock:
            self._active = True
            self._visible = True
            self._last_motion = self._clock()
            self._last_seq = None
            if recenter:
                self._target_x, self._target_y = self._bounds.center
                self._render_x, self._render_y = self._bounds.center

    def laser_off(self) -> None:
        with self._lock:
            self._active = False
            self._visible = False
            self._last_seq = None

    def recenter(self) -> None:
        with self._lock:
            cx, cy = self._bounds.center
            self._target_x, self._target_y = cx, cy
            self._render_x, self._render_y = cx, cy
            if self._active:
                self._visible = True
                self._last_motion = self._clock()

    # -- motion ---------------------------------------------------------------
    def apply_motion(self, dx: float, dy: float, seq: int | None = None) -> bool:
        """Apply one packet's angular displacement (radians). False = ignored."""
        if not (math.isfinite(dx) and math.isfinite(dy)):
            self._note_error("non-finite delta")
            return False
        with self._lock:
            if not self._active:
                self._ignored += 1
                self._note_error("motion while laser off")
                return False
            if seq is not None and self._last_seq is not None and seq == self._last_seq:
                self._ignored += 1
                self._note_error("duplicate sequence")
                return False
            if seq is not None:
                self._last_seq = seq
            dx = math.copysign(min(abs(dx), MAX_DELTA_RAD), dx)
            dy = math.copysign(min(abs(dy), MAX_DELTA_RAD), dy)
            if self._invert_x:
                dx = -dx
            if self._invert_y:
                dy = -dy
            new_x = self._target_x + dx * self._gain
            new_y = self._target_y - dy * self._gain  # +dy (pitch up) = up on screen
            self._target_x, self._target_y = self._bounds.clamp(new_x, new_y)
            self._packets += 1
            self._last_motion = self._clock()
            self._pending_since = self._last_motion
            self._visible = True
            self._last_error = None
            return True

    # -- rendering ------------------------------------------------------------
    def tick(self, now: float | None = None) -> LaserFrame:
        """Advance interpolation one frame and report what to draw."""
        now = self._clock() if now is None else now
        with self._lock:
            was_visible = self._visible
            was_x, was_y = self._render_x, self._render_y

            if self._pending_since is not None:
                self._latency_last = max(0.0, (now - self._pending_since) * 1000.0)
                self._latencies.append(self._latency_last)
                self._pending_since = None

            if not self._active:
                self._visible = False
            elif now - self._last_motion > self._auto_hide_s:
                self._visible = False

            if self._visible:
                alpha = self._smoothing
                dx = self._target_x - self._render_x
                dy = self._target_y - self._render_y
                if abs(dx) < 0.4:
                    self._render_x = self._target_x
                else:
                    self._render_x += dx * alpha
                if abs(dy) < 0.4:
                    self._render_y = self._target_y
                else:
                    self._render_y += dy * alpha
                self._render_x, self._render_y = self._bounds.clamp(self._render_x, self._render_y)
            else:
                self._render_x, self._render_y = self._target_x, self._target_y

            changed = (
                was_visible != self._visible
                or abs(was_x - self._render_x) > 0.05
                or abs(was_y - self._render_y) > 0.05
            )
            return LaserFrame(self._visible, self._render_x, self._render_y, changed)

    # -- introspection --------------------------------------------------------
    def latency_summary(self) -> tuple[float, float, float]:
        """(last, average, peak) apply→first-repaint latency in ms."""
        with self._lock:
            samples = self._latencies
            if not samples:
                return (self._latency_last, 0.0, 0.0)
            return (self._latency_last, sum(samples) / len(samples), max(samples))

    def stats(self, now: float | None = None) -> LaserStats:
        now = self._clock() if now is None else now
        with self._lock:
            age_ms = int((now - self._last_motion) * 1000) if self._last_motion else 0
            return LaserStats(self._packets, self._ignored, self._last_error, age_ms)

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            samples = self._latencies
            avg = sum(samples) / len(samples) if samples else 0.0
            peak = max(samples) if samples else 0.0
            return {
                "active": self._active,
                "visible": self._visible,
                "x": round(self._target_x, 1),
                "y": round(self._target_y, 1),
                "packets": self._packets,
                "ignored": self._ignored,
                "apply_to_paint_ms": round(self._latency_last, 1),
                "apply_to_paint_avg_ms": round(avg, 1),
                "apply_to_paint_max_ms": round(peak, 1),
            }

    def _note_error(self, message: str) -> None:
        self._last_error = message
