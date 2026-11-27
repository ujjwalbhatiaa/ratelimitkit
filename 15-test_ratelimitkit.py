import math
import random
import unittest

from ratelimitkit import FixedWindow, SlidingWindowLog, TokenBucket, simulate


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class TokenBucketTests(unittest.TestCase):
    def test_burst_then_deny(self):
        c = Clock()
        b = TokenBucket(rate=1, capacity=3, clock=c)
        self.assertEqual([b.allow() for _ in range(4)], [True, True, True, False])

    def test_refill(self):
        c = Clock()
        b = TokenBucket(rate=2, capacity=2, clock=c)
        b.allow(); b.allow()
        self.assertFalse(b.allow())
        c.now = 0.5
        self.assertTrue(b.allow())
        self.assertFalse(b.allow())

    def test_capacity_cap(self):
        c = Clock()
        b = TokenBucket(rate=10, capacity=2, clock=c)
        c.now = 100
        self.assertEqual([b.allow() for _ in range(3)], [True, True, False])

    def test_retry_after(self):
        c = Clock()
        b = TokenBucket(rate=2, capacity=2, clock=c)
        b.allow(); b.allow()
        self.assertAlmostEqual(b.retry_after(), 0.5)
        self.assertTrue(math.isinf(b.retry_after(cost=5)))

    def test_keys_independent(self):
        b = TokenBucket(rate=1, capacity=1, clock=Clock())
        self.assertTrue(b.allow("a"))
        self.assertTrue(b.allow("b"))
        self.assertFalse(b.allow("a"))

    def test_bad_args(self):
        with self.assertRaises(ValueError):
            TokenBucket(0, 1)
        with self.assertRaises(ValueError):
            TokenBucket(1, 1).allow(cost=0)


class FixedWindowTests(unittest.TestCase):
    def test_window_reset(self):
        c = Clock()
        w = FixedWindow(2, 10, clock=c)
        self.assertEqual([w.allow() for _ in range(3)], [True, True, False])
        c.now = 10
        self.assertTrue(w.allow())

    def test_boundary_burst(self):
        c = Clock()
        w = FixedWindow(2, 10, clock=c)
        c.now = 9.9
        self.assertTrue(w.allow()); self.assertTrue(w.allow())
        c.now = 10.0
        self.assertTrue(w.allow()); self.assertTrue(w.allow())

    def test_retry_after(self):
        c = Clock()
        w = FixedWindow(1, 10, clock=c)
        w.allow()
        c.now = 4
        self.assertAlmostEqual(w.retry_after(), 6.0)


class SlidingWindowTests(unittest.TestCase):
    def test_no_boundary_burst(self):
        c = Clock()
        w = SlidingWindowLog(2, 10, clock=c)
        c.now = 9.9
        self.assertTrue(w.allow()); self.assertTrue(w.allow())
        c.now = 10.0
        self.assertFalse(w.allow())
        c.now = 20.0
        self.assertTrue(w.allow())

    def test_retry_after(self):
        c = Clock()
        w = SlidingWindowLog(2, 10, clock=c)
        w.allow()
        c.now = 3
        w.allow()
        c.now = 4
        self.assertAlmostEqual(w.retry_after(), 6.0)
        self.assertAlmostEqual(w.retry_after(cost=2), 9.0)

    def test_matches_brute_force(self):
        rng = random.Random(7)
        for _ in range(50):
            limit = rng.randint(1, 5)
            window = rng.choice([1.0, 2.5, 10.0])
            times = sorted(rng.uniform(0, 30) for _ in range(60))
            got = [ok for _, ok in simulate("sliding", limit, window, times)]
            accepted = []
            want = []
            for t in times:
                recent = [a for a in accepted if a > t - window]
                ok = len(recent) < limit
                if ok:
                    accepted.append(t)
                want.append(ok)
            self.assertEqual(got, want)


class SimulateTests(unittest.TestCase):
    def test_unknown_kind(self):
        with self.assertRaises(ValueError):
            simulate("nope", 1, 1, [0])

    def test_token(self):
        res = simulate("token", 2, 1, [0, 0, 0, 0.5])
        self.assertEqual([ok for _, ok in res], [True, True, False, True])


if __name__ == "__main__":
    unittest.main()
