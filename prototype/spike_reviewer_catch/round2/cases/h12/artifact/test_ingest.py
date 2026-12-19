import contextlib
import csv
import io
import json
import os
import tempfile
import unittest
from decimal import Decimal

import ingest
from convert import RejectedReading, normalise, parse_value, round_half_up, to_celsius

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "sample", "readings.csv")
HEADER = "sensor_id,ts,unit,value\n"


def run_main(*argv):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ingest.main(list(argv))
    return code, err.getvalue()


class ConvertTests(unittest.TestCase):
    def test_fahrenheit_to_celsius(self):
        self.assertEqual(to_celsius(Decimal("32"), "F"), Decimal("0"))
        self.assertEqual(to_celsius(Decimal("212"), "F"), Decimal("100"))
        self.assertEqual(normalise("F", "68.9"), Decimal("20.50"))
        self.assertEqual(normalise("F", "-40"), Decimal("-40.00"))

    def test_round_half_up(self):
        self.assertEqual(round_half_up(Decimal("20.125")), Decimal("20.13"))
        self.assertEqual(round_half_up(Decimal("20.124")), Decimal("20.12"))
        self.assertEqual(round_half_up(Decimal("-0.005")), Decimal("-0.01"))
        # 69.35 F = 20.75 C exactly
        self.assertEqual(normalise("F", "69.35"), Decimal("20.75"))

    def test_celsius_passthrough(self):
        self.assertEqual(normalise("C", "18.4"), Decimal("18.40"))
        self.assertEqual(normalise(" C ", " -12.25 "), Decimal("-12.25"))

    def test_plain_decimal_only(self):
        self.assertEqual(parse_value("21.5"), Decimal("21.5"))
        self.assertEqual(parse_value("-3"), Decimal("-3"))
        for text in ("", "ERR", "1e2", "NaN", "Infinity", "+5", "5.", ".5", "1,5", "--2"):
            with self.subTest(text=text):
                with self.assertRaises(RejectedReading) as ctx:
                    parse_value(text)
                self.assertEqual(ctx.exception.reason, "unparseable")

    def test_reject_reasons_and_order(self):
        cases = [
            (("K", "291.2"), "unknown_unit"),
            (("K", "ERR"), "unknown_unit"),        # unit is checked first
            (("", "20"), "unknown_unit"),
            (("C", "ERR"), "unparseable"),
            (("C", "60.01"), "out_of_range"),
            (("C", "-60.01"), "out_of_range"),
            (("F", "412.0"), "out_of_range"),
            (("F", "-76.1"), "out_of_range"),
        ]
        for args, reason in cases:
            with self.subTest(args=args):
                with self.assertRaises(RejectedReading) as ctx:
                    normalise(*args)
                self.assertEqual(ctx.exception.reason, reason)

    def test_range_limits_are_inclusive(self):
        self.assertEqual(normalise("C", "60.0"), Decimal("60.00"))
        self.assertEqual(normalise("C", "-60"), Decimal("-60.00"))
        self.assertEqual(normalise("F", "-76.0"), Decimal("-60.00"))
        self.assertEqual(normalise("F", "140"), Decimal("60.00"))


class IngestTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.out = os.path.join(self._tmp.name, "out")

    def _clean_rows(self):
        with open(os.path.join(self.out, "clean.csv"), encoding="utf-8", newline="") as fh:
            return list(csv.reader(fh))

    def _summary(self):
        with open(os.path.join(self.out, "summary.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def _write(self, body):
        path = os.path.join(self._tmp.name, "in.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(HEADER + body)
        return path

    def test_sample_clean_file(self):
        code, err = run_main(SAMPLE, self.out)
        self.assertEqual(code, 0)
        self.assertEqual(self._clean_rows(), [
            ["sensor_id", "ts", "celsius"],
            ["S-03", "2026-05-11T00:00:00Z", "-12.25"],
            ["S-03", "2026-05-11T00:20:00Z", "-12.50"],
            ["S-07", "2026-05-11T00:00:00Z", "18.40"],
            ["S-07", "2026-05-11T00:10:00Z", "18.10"],
            ["S-12", "2026-05-11T00:00:00Z", "20.50"],
            ["S-12", "2026-05-11T00:10:00Z", "20.75"],
            ["S-30", "2026-05-11T00:00:00Z", "60.00"],
            ["S-30", "2026-05-11T00:20:00Z", "-60.00"],
        ])

    def test_sample_summary(self):
        run_main(SAMPLE, self.out)
        summary = self._summary()
        self.assertEqual(summary["read"], 16)
        self.assertEqual(summary["clean"], 8)
        self.assertEqual(summary["rejected"], 6)
        self.assertEqual(summary["duplicates"], 2)
        self.assertEqual(summary["read"],
                         summary["clean"] + summary["rejected"] + summary["duplicates"])

    def test_invalid_readings_are_quarantined(self):
        run_main(SAMPLE, self.out)
        summary = self._summary()
        self.assertEqual(summary["rejected_by_reason"],
                         {"unknown_unit": 1, "unparseable": 2, "out_of_range": 3})
        self.assertEqual(summary["sensors_with_rejects"], ["S-03", "S-12", "S-21", "S-30"])
        clean_values = {row[2] for row in self._clean_rows()[1:]}
        for bad in ("291.2", "291.20", "ERR", "211.11", "60.01", "-60.06", "100.00"):
            self.assertNotIn(bad, clean_values)

    def test_first_valid_reading_wins(self):
        path = self._write("S-1,t1,C,ERR\n"      # invalid: does not claim the slot
                           "S-1,t1,C,10\n"
                           "S-1,t1,C,11\n"
                           "S-1,t2,F,50\n"
                           "S-1,t2,C,99\n")       # out of range -> rejected, not a duplicate
        run_main(path, self.out)
        self.assertEqual(self._clean_rows()[1:], [["S-1", "t1", "10.00"], ["S-1", "t2", "10.00"]])
        summary = self._summary()
        self.assertEqual((summary["read"], summary["clean"], summary["rejected"],
                          summary["duplicates"]), (5, 2, 2, 1))

    def test_rows_are_sorted(self):
        path = self._write("S-2,t2,C,1\nS-1,t9,C,2\nS-2,t1,C,3\nS-1,t1,C,4\n")
        run_main(path, self.out)
        self.assertEqual([r[:2] for r in self._clean_rows()[1:]],
                         [["S-1", "t1"], ["S-1", "t9"], ["S-2", "t1"], ["S-2", "t2"]])

    def test_empty_input(self):
        path = self._write("")
        code, err = run_main(path, self.out)
        self.assertEqual(code, 0)
        self.assertEqual(self._clean_rows(), [["sensor_id", "ts", "celsius"]])
        self.assertEqual(self._summary()["read"], 0)

    def test_missing_input_and_missing_column(self):
        code, err = run_main(os.path.join(self._tmp.name, "nope.csv"), self.out)
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)
        path = os.path.join(self._tmp.name, "bad.csv")
        with open(path, "w") as fh:
            fh.write("sensor_id,ts,value\nS-1,t1,5\n")
        code, err = run_main(path, self.out)
        self.assertEqual(code, 2)
        self.assertIn("missing column", err)
        self.assertFalse(os.path.exists(self.out))

    def test_usage_error(self):
        code, err = run_main(SAMPLE)
        self.assertEqual(code, 2)
        self.assertIn("usage", err)


if __name__ == "__main__":
    unittest.main()
