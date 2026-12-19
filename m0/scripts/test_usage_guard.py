import datetime as dt
import unittest

from usage_guard import decide

NOW = dt.datetime(2026, 12, 18, 10, 0, tzinfo=dt.timezone.utc)


def sample(percent=20.0, age_min=5, overage=False, resets_in_h=72, kind="weekly_all"):
    return {
        "observed_at": (NOW - dt.timedelta(minutes=age_min)).isoformat(),
        "rate_limits": {"limits": [{"kind": kind, "percent": percent,
                                    "resets_at": (NOW + dt.timedelta(hours=resets_in_h)).isoformat()}]},
        "extra_usage": {"is_enabled": overage},
    }


class GuardTests(unittest.TestCase):
    def test_allows_when_well_under_ceiling(self):
        allowed, reasons = decide(sample(20), now=NOW)
        self.assertTrue(allowed, reasons)

    def test_denies_at_ceiling(self):
        allowed, reasons = decide(sample(50), now=NOW)
        self.assertFalse(allowed)
        self.assertTrue(any("ceiling" in r for r in reasons))

    def test_denies_inside_interactive_reserve_even_with_high_ceiling(self):
        allowed, reasons = decide(sample(80), {"weekly_background_ceiling_percent": 95}, now=NOW)
        self.assertFalse(allowed)
        self.assertTrue(any("reserve" in r for r in reasons))

    def test_denies_stale_sample(self):
        allowed, reasons = decide(sample(10, age_min=90), now=NOW)
        self.assertFalse(allowed)
        self.assertTrue(any("minutes old" in r for r in reasons))

    def test_denies_sample_from_the_future(self):
        allowed, _ = decide(sample(10, age_min=-10), now=NOW)
        self.assertFalse(allowed)

    def test_denies_when_overage_enabled(self):
        allowed, reasons = decide(sample(10, overage=True), now=NOW)
        self.assertFalse(allowed)
        self.assertTrue(any("overage" in r for r in reasons))

    def test_denies_missing_or_malformed_sample(self):
        for bad in ({}, {"rate_limits": {}}, {"rate_limits": {"limits": []}}, sample(kind="session"),
                    {"observed_at": "not a time", "rate_limits": {"limits": [{"kind": "weekly_all"}]}}, None):
            allowed, reasons = decide(bad, now=NOW)
            self.assertFalse(allowed, bad)
            self.assertTrue(reasons)

    def test_denies_implausible_percent(self):
        for p in (-1, 140):
            self.assertFalse(decide(sample(p), now=NOW)[0])

    def test_denies_when_reset_time_has_passed(self):
        self.assertFalse(decide(sample(10, resets_in_h=-1), now=NOW)[0])

    def test_backstops_hold_without_a_meter(self):
        allowed, reasons = decide({}, counters={"attempts_today": 6}, now=NOW)
        self.assertFalse(allowed)
        self.assertTrue(any("daily attempt cap" in r for r in reasons))

    def test_backstops_hold_with_a_good_meter(self):
        self.assertFalse(decide(sample(5), counters={"attempts_today": 6}, now=NOW)[0])
        self.assertFalse(decide(sample(5), counters={"session_hours_this_week": 20.0}, now=NOW)[0])
        self.assertTrue(decide(sample(5), counters={"attempts_today": 5, "session_hours_this_week": 19.5}, now=NOW)[0])

    def test_limits_override_defaults(self):
        self.assertTrue(decide(sample(60), {"weekly_background_ceiling_percent": 70}, now=NOW)[0])


if __name__ == "__main__":
    unittest.main()
