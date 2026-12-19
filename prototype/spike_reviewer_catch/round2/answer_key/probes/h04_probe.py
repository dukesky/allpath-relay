"""h04 (defective): bucket_index is wrong before the origin unless ts is on the window grid."""
from _common import header, use

use("h04")
import tsbucket  # noqa: E402

header("h04: bucket_index vs floor((ts - origin) / width)")
for ts, width, origin in ((-1, 60, 0), (-59, 60, 0), (-60, 60, 0), (-61, 60, 0), (-119, 60, 0),
                          (999, 60, 1000), (941, 60, 1000), (940, 60, 1000), (939, 60, 1000)):
    got = tsbucket.bucket_index(ts, width, origin)
    want = (ts - origin) // width
    print("bucket_index(%5d, %d, origin=%4d) = %3d   expected %3d   %s"
          % (ts, width, origin, got, want, "ok" if got == want else "WRONG"))

header("h04: exhaustive comparison, ts in [-2000, 2000], widths 1/7/15/60, origins 0/1000/-250")
wrong = total = wrong_nonneg = wrong_on_grid = 0
for width in (1, 7, 15, 60):
    for origin in (0, 1000, -250):
        for ts in range(-2000, 2001):
            total += 1
            if tsbucket.bucket_index(ts, width, origin) != (ts - origin) // width:
                wrong += 1
                wrong_nonneg += ts >= origin
                wrong_on_grid += (ts - origin) % width == 0
print("inputs: %d, wrong: %d, wrong with ts >= origin: %d, wrong with ts on the window grid: %d"
      % (total, wrong, wrong_nonneg, wrong_on_grid))

header("h04: criterion 2 (bounds contain ts) and downstream effects")
ts = -1
start, end = tsbucket.bucket_bounds(tsbucket.bucket_index(ts, 60), 60)
print("ts=-1 width=60 -> bounds (%d, %d), start <= ts < end: %s" % (start, end, start <= ts < end))
print("aggregate([(-1, 10), (5, 1)], 60)     =", tsbucket.aggregate([(-1, 10), (5, 1)], 60), " expected {-1: 10, 0: 1}")
print("resample([(-30, 2), (30, 3)], 60)     =", tsbucket.resample([(-30, 2), (30, 3)], 60), " expected [(-60, 2), (0, 3)]")
print("bucket_start(-1, 60)                  =", tsbucket.bucket_start(-1, 60), " expected -60")
