"""Behaviour scripts for TTLCache.

Each scenario is a cache configuration plus a list of steps that the test
module replays against a real ``TTLCache`` driven by a manual clock:

    ("put", key, value)        write an entry
    ("tick", seconds)          move the clock forward
    ("get", key, expected)     read; ``expected`` is the value, or MISS
    ("len", expected)          live entry count
    ("stats", expected_dict)   full statistics dictionary

All expected values are written out by hand from the specification.
"""

MISS = "<miss>"


def stats(hits=0, misses=0, evictions=0, expirations=0):
    return {"hits": hits, "misses": misses, "evictions": evictions, "expirations": expirations}


SCENARIOS = {
    # An entry is still readable one tick before its TTL and gone exactly at it.
    "expiry_boundary": {
        "capacity": 2, "ttl": 10,
        "steps": [
            ("put", "a", 1),
            ("tick", 9),
            ("get", "a", 1),
            ("tick", 1),
            ("get", "a", MISS),
            ("len", 0),
            ("stats", stats(hits=1, misses=1, expirations=1)),
        ],
    },
    # Reading does not keep an entry alive.
    "get_does_not_extend_ttl": {
        "capacity": 2, "ttl": 10,
        "steps": [
            ("put", "a", 1),
            ("tick", 6),
            ("get", "a", 1),
            ("tick", 6),
            ("get", "a", MISS),
            ("stats", stats(hits=1, misses=1, expirations=1)),
        ],
    },
    # Writing again restarts the TTL (and replaces the value).
    "put_restarts_ttl": {
        "capacity": 2, "ttl": 10,
        "steps": [
            ("put", "a", 1),
            ("tick", 6),
            ("put", "a", 2),
            ("tick", 6),
            ("get", "a", 2),
            ("tick", 4),
            ("get", "a", MISS),
            ("stats", stats(hits=1, misses=1, expirations=1)),
        ],
    },
    # A hit protects an entry from eviction; the other one goes.
    "lru_eviction_order": {
        "capacity": 2, "ttl": 100,
        "steps": [
            ("put", "a", 1),
            ("put", "b", 2),
            ("get", "a", 1),
            ("put", "c", 3),
            ("get", "b", MISS),
            ("get", "a", 1),
            ("get", "c", 3),
            ("len", 2),
            ("stats", stats(hits=3, misses=1, evictions=1)),
        ],
    },
    # Overwriting a live key is not an insert: nothing is evicted, and the
    # overwritten key becomes the most recently used one.
    "overwrite_does_not_evict": {
        "capacity": 2, "ttl": 100,
        "steps": [
            ("put", "a", 1),
            ("put", "b", 2),
            ("put", "a", 10),
            ("len", 2),
            ("stats", stats()),
            ("put", "c", 3),
            ("get", "a", 10),
            ("get", "b", MISS),
            ("get", "c", 3),
            ("stats", stats(hits=2, misses=1, evictions=1)),
        ],
    },
    # Expired entries are cleared before the capacity check, so a full cache
    # with one dead entry accepts a new key without evicting a live one.
    "expired_entries_free_capacity": {
        "capacity": 2, "ttl": 10,
        "steps": [
            ("put", "a", 1),
            ("tick", 5),
            ("put", "b", 2),
            ("tick", 5),
            ("put", "c", 3),
            ("get", "b", 2),
            ("get", "c", 3),
            ("get", "a", MISS),
            ("len", 2),
            ("stats", stats(hits=2, misses=1, expirations=1)),
        ],
    },
    # len() discovers two dead entries; later reads of the same keys are plain
    # misses and must not count the expirations a second time.
    "expiration_counted_once": {
        "capacity": 3, "ttl": 10,
        "steps": [
            ("put", "a", 1),
            ("put", "b", 2),
            ("tick", 10),
            ("len", 0),
            ("get", "a", MISS),
            ("get", "b", MISS),
            ("put", "c", 3),
            ("len", 1),
            ("stats", stats(misses=2, expirations=2)),
        ],
    },
    "len_excludes_expired": {
        "capacity": 3, "ttl": 10,
        "steps": [
            ("put", "a", 1),
            ("tick", 4),
            ("put", "b", 2),
            ("len", 2),
            ("tick", 6),
            ("len", 1),
            ("tick", 4),
            ("len", 0),
            ("stats", stats(expirations=2)),
        ],
    },
    # "a" was used more recently than "b" but is older; when it expires it is
    # the one that leaves, and "b" (the LRU entry) survives the next insert.
    "recently_used_entry_still_expires": {
        "capacity": 2, "ttl": 10,
        "steps": [
            ("put", "a", 1),
            ("tick", 3),
            ("put", "b", 2),
            ("tick", 3),
            ("get", "a", 1),
            ("tick", 4),
            ("put", "c", 3),
            ("get", "b", 2),
            ("get", "a", MISS),
            ("get", "c", 3),
            ("stats", stats(hits=3, misses=1, expirations=1)),
        ],
    },
    "capacity_one": {
        "capacity": 1, "ttl": 10,
        "steps": [
            ("put", "a", 1),
            ("put", "b", 2),
            ("get", "a", MISS),
            ("get", "b", 2),
            ("put", "b", 3),
            ("get", "b", 3),
            ("len", 1),
            ("stats", stats(hits=2, misses=1, evictions=1)),
        ],
    },
    # None is an ordinary value, not a miss.
    "none_is_a_value": {
        "capacity": 2, "ttl": 10,
        "steps": [
            ("put", "n", None),
            ("get", "n", None),
            ("get", "other", MISS),
            ("stats", stats(hits=1, misses=1)),
        ],
    },
}
