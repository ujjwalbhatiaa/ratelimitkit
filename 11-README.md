# ratelimitkit

Small, dependency-free rate limiters for Python with an injectable clock, so behaviour is deterministic and easy to test.

| Limiter | Rule | Trade-off |
| --- | --- | --- |
| `TokenBucket(rate, capacity)` | Steady refill, bursts up to capacity | Smooth, cheap |
| `FixedWindow(limit, window)` | N per aligned window | Cheapest, but allows 2N bursts across a boundary |
| `SlidingWindowLog(limit, window)` | N in any trailing window | Exact, stores one entry per accepted event |

## Use

```python
from ratelimitkit import TokenBucket

bucket = TokenBucket(rate=5, capacity=10)   # 5/sec, burst of 10
if bucket.allow("user-42"):
    handle()
else:
    wait = bucket.retry_after("user-42")    # seconds until it would pass
```

Every limiter has `allow(key="default", cost=1)` and `retry_after(key="default", cost=1)`. Keys are tracked independently. Pass `clock=` (a callable returning seconds) to control time in tests.

## CLI

Replay request timestamps and see what each algorithm does:

```
$ python ratelimitkit.py --kind fixed --limit 2 --window 10 9.9 9.95 10 10.1 10.2
9.9	allow
9.95	allow
10	allow
10.1	allow
10.2	deny
4/5 allowed

$ python ratelimitkit.py --kind sliding --limit 2 --window 10 9.9 9.95 10 10.1 10.2
9.9	allow
9.95	allow
10	deny
10.1	deny
10.2	deny
2/5 allowed
```

## Tests

```
python -m unittest -v
```

The sliding window test checks the implementation against a brute-force oracle on random inputs.

## License

MIT
