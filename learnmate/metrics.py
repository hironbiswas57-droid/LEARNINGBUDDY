"""Counts requests, errors, and response times for the last hour, in memory. Holds nothing about who asked for what."""

from collections import Counter
import re
import threading
import time
from typing import Any, Callable, Dict, List

MINUTES = 60
STEPS_MS = (25, 50, 100, 200, 300, 500, 750, 1000, 2000, 5000, 10000, 30000, 60000)
SCREEN_ERRORS_KEPT = 50
# These wait for an AI provider or stay open on purpose, so their times say nothing about the server.
_SLOW_BY_DESIGN = ("/ai/tutor/messages", "/events", "/curiosity/questions", "/curiosity/untangle", "/learning/artifacts", "/generate")


class Metrics:
    def __init__(self, clock: Callable[[], float] = time.time):
        self._clock, self._lock = clock, threading.Lock()
        self.reset()

    def reset(self) -> None:
        self.started = self._clock()
        self._minutes: Dict[int, Dict[str, Any]] = {}
        self._screens: Counter = Counter()

    def _minute(self) -> Dict[str, Any]:
        now = int(self._clock() // 60)
        if now not in self._minutes:
            for old in [minute for minute in self._minutes if minute <= now - MINUTES]:
                del self._minutes[old]
            self._minutes[now] = {"requests": 0, "errors": 0, "times": Counter(), "routes": Counter(), "ai": 0, "ai_failures": 0}
        return self._minutes[now]

    def request(self, route: str, status: int, ms: float) -> None:
        with self._lock:
            minute = self._minute()
            minute["requests"] += 1
            if status >= 500 and status != 503:  # 503 means "try again soon", such as when the AI provider is down.
                minute["errors"] += 1
                minute["routes"][route] += 1
            if not any(part in route for part in _SLOW_BY_DESIGN):
                minute["times"][next((step for step in STEPS_MS if ms <= step), STEPS_MS[-1])] += 1

    def ai_call(self, failed: bool) -> None:
        with self._lock:
            minute = self._minute()
            minute["ai"] += 1
            minute["ai_failures"] += failed

    def screen_error(self, name: str, screen: str) -> None:
        """An error in someone's browser. Only its type and the screen are kept, because messages can hold private text."""
        key = (name if re.fullmatch(r"[A-Za-z]{1,40}", name) else "Error", screen if re.fullmatch(r"[a-z-]{1,30}", screen) else "other")
        with self._lock:
            if key in self._screens or len(self._screens) < SCREEN_ERRORS_KEPT:
                self._screens[key] += 1

    def summary(self, minutes: int = MINUTES) -> Dict[str, Any]:
        first = int(self._clock() // 60) - minutes + 1
        with self._lock:
            recent = [dict(value) for minute, value in self._minutes.items() if minute >= first]
            times = sum((value["times"] for value in recent), Counter())
            routes = sum((value["routes"] for value in recent), Counter())
            screens = self._screens.most_common(20)
        total = {name: sum(value[name] for value in recent) for name in ("requests", "errors", "ai", "ai_failures")}
        return {
            **total, "timed": sum(times.values()), "typical_ms": _percentile(times, .5), "slow_ms": _percentile(times, .95),
            "failing_routes": [{"route": route, "errors": count} for route, count in routes.most_common(10)],
            "screen_errors": [{"error": name, "screen": screen, "count": count} for (name, screen), count in screens],
        }


def _percentile(times: Counter, share: float) -> int:
    """The step that this share of requests finished within."""
    wanted, seen = sum(times.values()) * share, 0
    for step in STEPS_MS:
        seen += times[step]
        if seen and seen >= wanted:
            return step
    return 0


def problems(recent: Dict[str, Any], hour: Dict[str, Any], storage_failures: int) -> List[str]:
    """What needs attention. Small numbers are ignored, so one unlucky request raises no alarm."""
    found = []
    if recent["errors"] >= 5 and recent["errors"] > recent["requests"] * .02:
        found.append("errors")
    if recent["timed"] >= 50 and recent["slow_ms"] > 2000:
        found.append("slow")
    if hour["ai_failures"] >= 3 and hour["ai_failures"] * 2 > hour["ai"]:
        found.append("ai")
    if storage_failures >= 3:
        found.append("storage")
    return found


metrics = Metrics()
