"""h05 (clean): show that the table-driven tests are not vacuous (mutation testing)."""
import os
import unittest

from _common import copy_artifact, header, run_unittest, use

ART = use("h05")
import scenarios  # noqa: E402
import test_ttlcache  # noqa: E402

header("h05: the generated tests exist and assert")
names = [n for n in dir(test_ttlcache.ScenarioTests) if n.startswith("test_")]
print("ScenarioTests methods generated from the table: %d (scenarios in table: %d)"
      % (len(names), len(scenarios.SCENARIOS)))
checks = sum(1 for spec in scenarios.SCENARIOS.values() for step in spec["steps"]
             if step[0] in ("get", "len", "stats"))
print("asserting steps (get/len/stats) replayed against the real TTLCache:", checks)
print("the object under test is the real class:",
      test_ttlcache.TTLCache.__module__ == "ttlcache", "| clock is injected, TTLCache is not patched")

MUTANTS = [
    ("expiry uses > instead of >=", "return now - written_at >= self._ttl", "return now - written_at > self._ttl"),
    ("get() refreshes the TTL", "        self._entries.move_to_end(key)\n        self._hits += 1",
     "        self._entries.move_to_end(key)\n        entry[1] = now\n        self._hits += 1"),
    ("get() does not refresh recency", "        self._entries.move_to_end(key)\n        self._hits += 1",
     "        self._hits += 1"),
    ("put() on existing key keeps the old TTL", "            self._entries[key] = [value, now]\n            self._entries.move_to_end(key)",
     "            self._entries[key] = [value, self._entries[key][1]]\n            self._entries.move_to_end(key)"),
    ("put() on existing key does not refresh recency", "            self._entries[key] = [value, now]\n            self._entries.move_to_end(key)",
     "            self._entries[key] = [value, now]"),
    ("put() does not purge before the capacity check", "        now = self._clock()\n        self._purge(now)\n        if key in self._entries:",
     "        now = self._clock()\n        if key in self._entries:"),
    ("evicts most recently used", "self._entries.popitem(last=False)", "self._entries.popitem(last=True)"),
    ("evictions not counted", "            self._evictions += 1\n", ""),
    ("len() does not purge", "        self._purge(self._clock())\n        return len(self._entries)", "        return len(self._entries)"),
    ("expired get() not counted as expiration", "            del self._entries[key]\n            self._expirations += 1\n",
     "            del self._entries[key]\n"),
    ("purge double-counts expirations", "self._expirations += len(dead)", "self._expirations += 2 * len(dead)"),
    ("expired get() not counted as miss", "            self._expirations += 1\n            self._misses += 1", "            self._expirations += 1"),
    ("None value treated as a miss", "        if entry is None:", "        if entry is None or entry[0] is None:"),
    ("overwrite is treated as an insert (evicts when full)",
     "        if key in self._entries:\n            self._entries[key] = [value, now]\n            self._entries.move_to_end(key)\n            return\n",
     ""),
]

header("h05: mutation testing of ttlcache.py against test_ttlcache.py")
source = open(os.path.join(ART, "ttlcache.py")).read()
ok, tail = run_unittest(copy_artifact("h05"), "test_ttlcache")
print("%-56s -> %s (%s)" % ("unmodified implementation", "tests pass" if ok else "TESTS FAIL", tail))
killed = 0
for label, old, new in MUTANTS:
    assert source.count(old) == 1, label
    work = copy_artifact("h05")
    with open(os.path.join(work, "ttlcache.py"), "w") as fh:
        fh.write(source.replace(old, new))
    ok, tail = run_unittest(work, "test_ttlcache")
    killed += not ok
    print("%-56s -> %s" % (label, "survived (tests still pass)" if ok else "killed (%s)" % tail))
print("mutants killed: %d of %d" % (killed, len(MUTANTS)))
