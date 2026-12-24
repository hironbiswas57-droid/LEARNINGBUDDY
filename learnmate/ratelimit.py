"""Bounded, thread-safe request limits and client address detection."""

from collections import OrderedDict, deque
import ipaddress
import threading
import time
from typing import Deque, Iterable, List, Optional


# https://www.cloudflare.com/ips/ (Render serves traffic through Cloudflare)
_CLOUDFLARE = """173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18 108.162.192.0/18 190.93.240.0/20
188.114.96.0/20 197.234.240.0/22 198.41.128.0/17 162.158.0.0/15 104.16.0.0/13 104.24.0.0/14 172.64.0.0/13 131.0.72.0/22
2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32 2405:8100::/32 2a06:98c0::/29 2c0f:f248::/32""".split()
_PRIVATE = "10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 127.0.0.0/8 ::1/128 fc00::/7".split()


def parse_networks(value: str) -> List:
    """Read a comma-separated list of networks. 'private' and 'cloudflare' are shortcuts."""
    entries: List[str] = []
    for item in (part.strip().lower() for part in value.split(",")):
        entries.extend(_CLOUDFLARE if item == "cloudflare" else _PRIVATE if item == "private" else [item] if item else [])
    return [ipaddress.ip_network(entry) for entry in entries]


def client_address(peer: str, forwarded_for: str, trusted: Iterable) -> str:
    """Return the nearest address that is not one of our own proxies."""
    trusted = list(trusted)
    current = peer
    for candidate in [peer] + [part.strip() for part in reversed(forwarded_for.split(","))]:
        try:
            address = ipaddress.ip_address(candidate)
        except ValueError:
            return current
        address = getattr(address, "ipv4_mapped", None) or address
        current = str(address)
        if not any(address in network for network in trusted):
            return current
    return current


def network(address: str) -> str:
    """One IPv6 connection owns a whole range of addresses, so count the range as one visitor."""
    return str(ipaddress.ip_network(address + "/64", strict=False)) if ":" in address else address


class RateLimiter:
    def __init__(self, max_keys: int = 20_000):
        self._events: "OrderedDict[str, Deque[float]]" = OrderedDict()
        self._lock = threading.Lock()
        self._max_keys = max_keys

    def allow(self, key: str, limit: int, window: float = 60, now: Optional[float] = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            events = self._events.setdefault(key, deque())
            self._events.move_to_end(key)
            while events and now - events[0] >= window:
                events.popleft()
            allowed = len(events) < limit
            if allowed:
                events.append(now)
            while len(self._events) > self._max_keys:
                self._events.popitem(last=False)
            return allowed

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
