from __future__ import annotations

import time

import pytest
from slidebeam.core.session import (
    AuthLimiter,
    ClientInfo,
    ClientRegistry,
    TokenStore,
)


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_token_store_rotate_and_match():
    persisted: list[str] = []
    store = TokenStore(persist=persisted.append)
    token = store.token
    assert len(token) == 6 and persisted == [token]
    assert store.matches(token)
    assert not store.matches(token.lower())
    assert not store.matches(None)

    rotated = store.rotate()
    assert rotated != token
    assert store.token == rotated
    assert persisted == [token, rotated]
    assert not store.matches(token)


def test_token_store_masked_never_leaks_full_token():
    store = TokenStore(token="K7M2QX")
    masked = store.masked()
    assert masked == "K7••QX"
    assert "M2" not in masked


def test_token_store_ignores_invalid_loaded_token():
    store = TokenStore(loaded="bad")
    assert len(store.token) == 6


def test_auth_limiter_bans_after_three_failures():
    clock = Clock()
    limiter = AuthLimiter(clock=clock)
    assert not limiter.is_banned("10.0.0.5")
    assert limiter.record_failure("10.0.0.5") is False
    clock.now += 1
    assert limiter.record_failure("10.0.0.5") is False
    clock.now += 1
    assert limiter.record_failure("10.0.0.5") is True
    assert limiter.is_banned("10.0.0.5")
    assert limiter.ban_remaining("10.0.0.5") == pytest.approx(60.0, abs=1)
    # unrelated IP unaffected
    assert not limiter.is_banned("10.0.0.6")


def test_auth_limiter_window_expiry():
    clock = Clock()
    limiter = AuthLimiter(clock=clock)
    limiter.record_failure("10.0.0.5")
    limiter.record_failure("10.0.0.5")
    clock.now += 30  # outside the 10 s window
    assert limiter.record_failure("10.0.0.5") is False


def test_auth_limiter_ban_expiry_and_success_reset():
    clock = Clock()
    limiter = AuthLimiter(clock=clock)
    for _ in range(3):
        limiter.record_failure("10.0.0.5")
    assert limiter.is_banned("10.0.0.5")
    clock.now += 61
    assert not limiter.is_banned("10.0.0.5")

    limiter.record_failure("10.0.0.6")
    limiter.record_failure("10.0.0.6")
    limiter.record_success("10.0.0.6")
    assert limiter.record_failure("10.0.0.6") is False


def test_auth_limiter_entry_limit():
    clock = Clock()
    limiter = AuthLimiter(max_entries=4, clock=clock)
    for index in range(10):
        limiter.record_failure(f"10.0.0.{index}")
    assert len(limiter._entries) == 4  # noqa: SLF001 - internal cap is the contract


def _client(ip: str = "10.0.0.5", session: str = "aaaaaa") -> ClientInfo:
    now = time.monotonic()
    return ClientInfo(
        ip=ip,
        device="Pixel 7",
        app_version="0.1.0",
        session=session,
        connected_at=now,
        last_seen=now,
    )


def test_registry_add_touch_remove():
    registry = ClientRegistry()
    registry.add(_client())
    assert registry.count() == 1
    assert registry.get("10.0.0.5").display_name == "Pixel 7"
    registry.touch("10.0.0.5", 5.0)
    assert registry.get("10.0.0.5").last_seen == 5.0
    removed = registry.remove("10.0.0.5")
    assert removed is not None and removed.ip == "10.0.0.5"
    assert registry.count() == 0


def test_registry_remove_session_guards_reconnects():
    registry = ClientRegistry()
    registry.add(_client(session="new111"))
    assert registry.remove_session("10.0.0.5", "old111") is None
    assert registry.count() == 1
    removed = registry.remove_session("10.0.0.5", "new111")
    assert removed is not None
    assert registry.count() == 0


def test_registry_ips_and_clear():
    registry = ClientRegistry()
    registry.add(_client("10.0.0.5"))
    registry.add(_client("10.0.0.6"))
    assert registry.ips() == {"10.0.0.5", "10.0.0.6"}
    assert [c.ip for c in registry.all()] == ["10.0.0.5", "10.0.0.6"]
    assert len(registry.clear()) == 2
    assert registry.count() == 0
