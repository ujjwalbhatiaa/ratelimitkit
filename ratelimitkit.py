"""ratelimitkit: small rate limiters with an injectable clock.

Three algorithms, all deterministic when you pass your own clock:

- TokenBucket: steady refill rate with bursts up to a capacity.
- FixedWindow: at most N events per aligned time window.
- SlidingWindowLog: at most N events in any trailing window (exact).

Every limiter has allow(key="default", cost=1) -> bool and
retry_after(key="default", cost=1) -> float (seconds until it would pass).
Standard library only.
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from collections import deque
from typing import Callable, Deque, Dict, List, Tuple

Clock = Callable[[], float]

__all__ = ["TokenBucket", "FixedWindow", "SlidingWindowLog", "simulate", "main"]


class TokenBucket:
    """Refills `rate` tokens per second up to `capacity`. Starts full."""

    def __init__(self, rate: float, capacity: float, clock: Clock = time.monotonic):
        if rate <= 0 or capacity <= 0:
            raise ValueError("rate and capacity must be positive")
        self.rate = float(rate)
        self.capacity = float(capacity)
        self._clock = clock
        self._state: Dict[str, Tuple[float, float]] = {}

    def _refill(self, key: str) -> float:
        now = self._clock()
        tokens, last = self._state.get(key, (self.capacity, now))
        tokens = min(self.capacity, tokens + max(0.0, now - last) * self.rate)
        self._state[key] = (tokens, now)
        return tokens

    def allow(self, key: str = "default", cost: float = 1) -> bool:
        if cost <= 0:
            raise ValueError("cost must be positive")
        if cost > self.capacity:
            return False
        tokens = self._refill(key)
        if tokens >= cost:
            self._state[key] = (tokens - cost, self._state[key][1])
            return True
        return False

    def retry_after(self, key: str = "default", cost: float = 1) -> float:
        if cost > self.capacity:
            return math.inf
        tokens = self._refill(key)
        return max(0.0, (cost - tokens) / self.rate)


class FixedWindow:
    """At most `limit` units per aligned window of `window` seconds."""

    def __init__(self, limit: int, window: float, clock: Clock = time.monotonic):
        if limit <= 0 or window <= 0:
            raise ValueError("limit and window must be positive")
        self.limit = limit
        self.window = float(window)
        self._clock = clock
        self._state: Dict[str, Tuple[int, int]] = {}

    def _current(self, key: str) -> Tuple[int, int]:
        idx = int(self._clock() // self.window)
        cur_idx, used = self._state.get(key, (idx, 0))
        if cur_idx != idx:
            used = 0
        self._state[key] = (idx, used)
        return idx, used

    def allow(self, key: str = "default", cost: int = 1) -> bool:
        if cost <= 0:
            raise ValueError("cost must be positive")
        idx, used = self._current(key)
        if used + cost > self.limit:
            return False
        self._state[key] = (idx, used + cost)
        return True

    def retry_after(self, key: str = "default", cost: int = 1) -> float:
        if cost > self.limit:
            return math.inf
        idx, used = self._current(key)
        if used + cost <= self.limit:
            return 0.0
        return (idx + 1) * self.window - self._clock()


class SlidingWindowLog:
    """At most `limit` units in any trailing `window` seconds."""

    def __init__(self, limit: int, window: float, clock: Clock = time.monotonic):
        if limit <= 0 or window <= 0:
            raise ValueError("limit and window must be positive")
        self.limit = limit
        self.window = float(window)
        self._clock = clock
        self._log: Dict[str, Deque[Tuple[float, int]]] = {}
        self._used: Dict[str, int] = {}

    def _evict(self, key: str) -> Deque[Tuple[float, int]]:
        now = self._clock()
        log = self._log.setdefault(key, deque())
        used = self._used.get(key, 0)
        while log and log[0][0] <= now - self.window:
            used -= log.popleft()[1]
        self._used[key] = used
        return log

    def allow(self, key: str = "default", cost: int = 1) -> bool:
        if cost <= 0:
            raise ValueError("cost must be positive")
        log = self._evict(key)
        if self._used[key] + cost > self.limit:
            return False
        log.append((self._clock(), cost))
        self._used[key] += cost
        return True

    def retry_after(self, key: str = "default", cost: int = 1) -> float:
        if cost > self.limit:
            return math.inf
        log = self._evict(key)
        over = self._used[key] + cost - self.limit
        if over <= 0:
            return 0.0
        freed = 0
        for ts, c in log:
            freed += c
            if freed >= over:
                return max(0.0, ts + self.window - self._clock())
        return math.inf


class _FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def simulate(kind: str, limit: float, window: float, times: List[float]) -> List[Tuple[float, bool]]:
    """Replay request timestamps against a limiter on a fake clock."""
    clock = _FakeClock()
    if kind == "token":
        limiter = TokenBucket(rate=limit / window, capacity=limit, clock=clock)
    elif kind == "fixed":
        limiter = FixedWindow(int(limit), window, clock=clock)
    elif kind == "sliding":
        limiter = SlidingWindowLog(int(limit), window, clock=clock)
    else:
        raise ValueError("unknown kind: " + kind)
    out = []
    for t in sorted(times):
        clock.now = t
        out.append((t, limiter.allow()))
    return out


def main(argv: List[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ratelimitkit", description="Replay request times against a rate limiter.")
    p.add_argument("--kind", choices=["token", "fixed", "sliding"], default="sliding")
    p.add_argument("--limit", type=float, required=True, help="events (or bucket capacity) per window")
    p.add_argument("--window", type=float, default=1.0, help="window in seconds")
    p.add_argument("times", nargs="*", type=float, help="request timestamps in seconds (or read stdin)")
    args = p.parse_args(argv)
    times = args.times or [float(x) for x in sys.stdin.read().split()]
    allowed = 0
    for t, ok in simulate(args.kind, args.limit, args.window, times):
        print(f"{t:g}\t{'allow' if ok else 'deny'}")
        allowed += ok
    print(f"{allowed}/{len(times)} allowed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
