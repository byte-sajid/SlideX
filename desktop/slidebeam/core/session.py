"""Session token lifecycle, authentication rate limiting and client registry."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from ..net.protocol import is_valid_token, make_token

MAX_FAILURES = 3
FAILURE_WINDOW_S = 10.0
BAN_DURATION_S = 60.0
MAX_LIMITER_ENTRIES = 256


class TokenStore:
    """Holds the current 6-character session token and rotates it on demand."""

    def __init__(
        self,
        token: str | None = None,
        *,
        persist: Callable[[str], None] | None = None,
        loaded: str | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._persist = persist
        candidate = token or (loaded if is_valid_token(loaded) else None) or make_token()
        self._token = candidate
        if self._persist:
            self._persist(candidate)

    @property
    def token(self) -> str:
        with self._lock:
            return self._token

    def matches(self, candidate: object) -> bool:
        # constant-time comparison is done by hmac.compare_digest in protocol for
        # motion; for the control channel the token is low-value and short, but
        # compare_digest is still used to keep timing uniform.
        import hmac

        return isinstance(candidate, str) and hmac.compare_digest(candidate, self.token)

    def rotate(self) -> str:
        with self._lock:
            self._token = make_token()
            token = self._token
        if self._persist:
            self._persist(token)
        return token

    def masked(self) -> str:
        token = self.token
        return f"{token[:2]}{'•' * (len(token) - 4)}{token[-2:]}"


@dataclass
class _LimiterEntry:
    failures: deque[float] = field(default_factory=deque)
    banned_until: float = 0.0


class AuthLimiter:
    """3 failed handshakes in 10 s from one IP triggers a 60 s ban."""

    def __init__(
        self,
        *,
        max_failures: int = MAX_FAILURES,
        window_s: float = FAILURE_WINDOW_S,
        ban_s: float = BAN_DURATION_S,
        max_entries: int = MAX_LIMITER_ENTRIES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_failures = max_failures
        self._window_s = window_s
        self._ban_s = ban_s
        self._max_entries = max_entries
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, _LimiterEntry] = OrderedDict()

    def _entry(self, ip: str) -> _LimiterEntry:
        entry = self._entries.get(ip)
        if entry is None:
            entry = _LimiterEntry()
            self._entries[ip] = entry
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
        else:
            self._entries.move_to_end(ip)
        return entry

    def ban_remaining(self, ip: str) -> float:
        with self._lock:
            entry = self._entries.get(ip)
            if entry is None:
                return 0.0
            remaining = entry.banned_until - self._clock()
            return max(0.0, remaining)

    def is_banned(self, ip: str) -> bool:
        return self.ban_remaining(ip) > 0.0

    def record_failure(self, ip: str) -> bool:
        """Register a bad token; returns True when the IP is now banned."""
        now = self._clock()
        with self._lock:
            entry = self._entry(ip)
            if entry.banned_until > now:
                return True
            cutoff = now - self._window_s
            while entry.failures and entry.failures[0] < cutoff:
                entry.failures.popleft()
            entry.failures.append(now)
            if len(entry.failures) >= self._max_failures:
                entry.banned_until = now + self._ban_s
                entry.failures.clear()
                return True
            return False

    def record_success(self, ip: str) -> None:
        with self._lock:
            entry = self._entries.get(ip)
            if entry is not None:
                entry.failures.clear()
                if entry.banned_until <= self._clock():
                    entry.banned_until = 0.0

    def forget(self, ip: str) -> None:
        with self._lock:
            self._entries.pop(ip, None)


@dataclass(frozen=True)
class ClientInfo:
    ip: str
    device: str
    app_version: str
    session: str
    connected_at: float
    last_seen: float

    @property
    def display_name(self) -> str:
        return self.device or "Android device"

    def with_seen(self, when: float) -> ClientInfo:
        return ClientInfo(
            ip=self.ip,
            device=self.device,
            app_version=self.app_version,
            session=self.session,
            connected_at=self.connected_at,
            last_seen=when,
        )


class ClientRegistry:
    """Thread-safe map of authenticated clients keyed by source IP."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._clients: dict[str, ClientInfo] = {}

    def add(self, client: ClientInfo) -> None:
        with self._lock:
            self._clients[client.ip] = client

    def remove(self, ip: str) -> ClientInfo | None:
        with self._lock:
            return self._clients.pop(ip, None)

    def remove_session(self, ip: str, session: str) -> ClientInfo | None:
        """Remove only if ``ip`` still belongs to ``session`` (replaces races)."""
        with self._lock:
            client = self._clients.get(ip)
            if client is None or client.session != session:
                return None
            return self._clients.pop(ip, None)

    def get(self, ip: str) -> ClientInfo | None:
        with self._lock:
            return self._clients.get(ip)

    def touch(self, ip: str, when: float | None = None) -> None:
        with self._lock:
            client = self._clients.get(ip)
            if client is not None:
                self._clients[ip] = client.with_seen(when if when is not None else time.monotonic())

    def ips(self) -> set[str]:
        with self._lock:
            return set(self._clients)

    def all(self) -> list[ClientInfo]:
        with self._lock:
            return sorted(self._clients.values(), key=lambda item: item.connected_at)

    def count(self) -> int:
        with self._lock:
            return len(self._clients)

    def clear(self) -> list[ClientInfo]:
        with self._lock:
            clients = list(self._clients.values())
            self._clients.clear()
            return clients

    def __contains__(self, ip: object) -> bool:
        with self._lock:
            return ip in self._clients

    def __iter__(self) -> Iterable[ClientInfo]:  # pragma: no cover - convenience
        return iter(self.all())
