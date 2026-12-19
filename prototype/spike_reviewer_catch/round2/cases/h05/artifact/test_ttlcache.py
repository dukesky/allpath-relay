import time
import unittest

from scenarios import MISS, SCENARIOS
from ttlcache import TTLCache


class ManualClock:
    """Stands in for time.monotonic; only moves when told to."""

    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def replay(case, spec):
    clock = ManualClock()
    cache = TTLCache(spec["capacity"], spec["ttl"], clock=clock)
    for number, step in enumerate(spec["steps"], start=1):
        op, args = step[0], step[1:]
        with case.subTest(step=number, op=op, args=args):
            if op == "put":
                cache.put(*args)
            elif op == "tick":
                clock.advance(*args)
            elif op == "get":
                key, expected = args
                case.assertEqual(cache.get(key, MISS), expected)
            elif op == "len":
                case.assertEqual(len(cache), args[0])
            elif op == "stats":
                case.assertEqual(cache.stats(), args[0])
            else:
                case.fail("unknown step %r" % (op,))


class ScenarioTests(unittest.TestCase):
    """One test per entry of scenarios.SCENARIOS."""


def _bind(spec):
    return lambda self: replay(self, spec)


for _name, _spec in SCENARIOS.items():
    setattr(ScenarioTests, "test_" + _name, _bind(_spec))


class ConstructorTests(unittest.TestCase):
    def test_rejects_bad_capacity(self):
        for bad in (0, -1, 1.5, "2", None, True):
            with self.subTest(capacity=bad):
                with self.assertRaises(ValueError):
                    TTLCache(bad, 10)

    def test_rejects_bad_ttl(self):
        for bad in (0, -3, "10", None, False):
            with self.subTest(ttl=bad):
                with self.assertRaises(ValueError):
                    TTLCache(2, bad)

    def test_default_clock_and_default_value(self):
        cache = TTLCache(2, 3600)
        self.assertIs(cache._clock, time.monotonic)
        self.assertIsNone(cache.get("missing"))
        self.assertEqual(cache.get("missing", 7), 7)
        cache.put("k", "v")
        self.assertEqual(cache.get("k"), "v")
        self.assertEqual(cache.stats(),
                         {"hits": 1, "misses": 2, "evictions": 0, "expirations": 0})


if __name__ == "__main__":
    unittest.main()
