"""Worked examples for the README.  Run with ``python examples.py``."""
import tsbucket

MINUTE = 60
HOUR = 3600


def requests_per_minute():
    """Per-minute request counts for a short burst."""
    stamps = [1000, 1003, 1010, 1061, 1062, 1185, 1190, 1199]
    counts = tsbucket.count_by_bucket(stamps, MINUTE, origin=1000)
    return tsbucket.fill_gaps(counts)


def hourly_energy():
    """Hourly energy totals (Wh) from out-of-order meter readings."""
    readings = [(7300, 40), (120, 55), (3700, 35), (3599, 20), (7205, 15)]
    return tsbucket.resample(readings, HOUR)


def shift_report():
    """Shifts are 8 hours long and the first one starts at 06:00 (21600 s)."""
    origin = 6 * HOUR
    events = [(6 * HOUR, "open"), (13 * HOUR + 59 * MINUTE, "audit"),
              (14 * HOUR, "handover"), (22 * HOUR, "close")]
    return tsbucket.aggregate(events, 8 * HOUR, origin=origin, fn=list)


def main():
    print("requests per minute:", requests_per_minute())
    print("hourly energy:      ", hourly_energy())
    print("shift report:       ", shift_report())


if __name__ == "__main__":
    main()
