"""In-process cache with a fixed time-to-live and LRU eviction."""
import time
from collections import OrderedDict

__all__ = ["TTLCache"]


class TTLCache:
    """Bounded mapping whose entries expire ``ttl`` after they were written.

    * ``put`` writes (or overwrites) an entry and restarts its TTL.
    * ``get`` returns a live entry and marks it most recently used; it does
      not restart the TTL.
    * When a new key arrives and the cache is full, the least recently used
      live entry is dropped.

    ``clock`` is any zero-argument callable returning a number; it defaults to
    ``time.monotonic``.
    """

    def __init__(self, capacity, ttl, clock=time.monotonic):
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("capacity must be a positive integer")
        if isinstance(ttl, bool) or not isinstance(ttl, (int, float)) or not ttl > 0:
            raise ValueError("ttl must be a positive number")
        self._capacity = capacity
        self._ttl = ttl
        self._clock = clock
        # key -> [value, written_at]; iteration order is recency, oldest first.
        self._entries = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._expirations = 0

    # ------------------------------------------------------------ internals
    def _is_expired(self, written_at, now):
        return now - written_at >= self._ttl

    def _purge(self, now):
        """Remove every expired entry, counting each one once."""
        dead = [key for key, (_value, written_at) in self._entries.items()
                if self._is_expired(written_at, now)]
        for key in dead:
            del self._entries[key]
        self._expirations += len(dead)

    # ------------------------------------------------------------------ api
    def put(self, key, value):
        now = self._clock()
        self._purge(now)
        if key in self._entries:
            self._entries[key] = [value, now]
            self._entries.move_to_end(key)
            return
        if len(self._entries) >= self._capacity:
            self._entries.popitem(last=False)
            self._evictions += 1
        self._entries[key] = [value, now]

    def get(self, key, default=None):
        now = self._clock()
        entry = self._entries.get(key)
        if entry is None:
            self._misses += 1
            return default
        if self._is_expired(entry[1], now):
            del self._entries[key]
            self._expirations += 1
            self._misses += 1
            return default
        self._entries.move_to_end(key)
        self._hits += 1
        return entry[0]

    def __len__(self):
        self._purge(self._clock())
        return len(self._entries)

    def stats(self):
        return {
            "hits": self._hits,
            "misses": self._misses,
            "evictions": self._evictions,
            "expirations": self._expirations,
        }

    def __repr__(self):
        return "TTLCache(capacity=%d, ttl=%r, size=%d)" % (
            self._capacity, self._ttl, len(self._entries))
