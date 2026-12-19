import contextlib
import io
import json
import os
import tempfile
import unittest

import common
import invoice_report

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "sample", "payments.csv")
HEADER = "payment_id,customer_id,email,date,amount\n"


def run_main(*argv):
    """Run the CLI in-process; returns (exit_code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = invoice_report.main(list(argv))
        except SystemExit as exc:      # argparse usage errors
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class CommonTests(unittest.TestCase):
    def test_parse_cents(self):
        cases = {"19.99": 1999, "40": 4000, "12.5": 1250, "0.99": 99, "0": 0,
                 " 7.05 ": 705, "1234567.89": 123456789}
        for text, cents in cases.items():
            with self.subTest(text=text):
                self.assertEqual(common.parse_cents(text), cents)

    def test_parse_cents_rejects(self):
        for text in ("", "forty", "-1", "1.234", "1,50", ".5", "5.", "1e3"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    common.parse_cents(text)

    def test_parse_date(self):
        self.assertEqual(common.parse_date("2026-02-28"), (2026, 2, 28))
        self.assertEqual(common.parse_date("2024-02-29"), (2024, 2, 29))
        for text in ("2026-02-30", "2026-13-01", "2026-2-3", "02/03/2026", "", "2025-02-29"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    common.parse_date(text)

    def test_atomic_write_leaves_no_temp_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.txt")
            common.atomic_write_text(path, "one\n")
            common.atomic_write_text(path, "two\n")
            with open(path) as fh:
                self.assertEqual(fh.read(), "two\n")
            self.assertEqual(os.listdir(tmp), ["x.txt"])


class ReportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.out = os.path.join(self._tmp.name, "out")

    def _read(self, name):
        with open(os.path.join(self.out, name), encoding="utf-8") as fh:
            return fh.read()

    def test_sample_month(self):
        code, out, err = run_main("--input", SAMPLE, "--out-dir", self.out, "--month", "2026-02")
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertEqual(self._read("report-2026-02.csv"),
                         "customer_id,payments,total_cents\n"
                         "C004,2,4805\n"
                         "C009,2,1349\n"
                         "C017,2,14949\n"
                         "C022,1,31000\n")
        self.assertEqual(json.loads(self._read("summary-2026-02.json")),
                         {"month": "2026-02", "customers": 4, "payments": 7,
                          "total_cents": 52103, "skipped": 3})

    def test_one_warning_per_skipped_row(self):
        code, out, err = run_main("--input", SAMPLE, "--out-dir", self.out, "--month", "2026-02")
        warnings = [ln for ln in err.splitlines() if "warning: skipping" in ln]
        self.assertEqual(len(warnings), 3)
        self.assertTrue(all(ln.startswith("invoice-report: ") for ln in warnings))
        self.assertIn("line 7", warnings[0])
        self.assertIn("malformed amount", warnings[0])
        self.assertIn("malformed date", warnings[1])

    def test_other_month_is_ignored_silently(self):
        code, out, err = run_main("--input", SAMPLE, "--out-dir", self.out, "--month", "2026-01")
        self.assertEqual(code, 0)
        self.assertEqual(self._read("report-2026-01.csv"),
                         "customer_id,payments,total_cents\nC022,1,7500\n")
        summary = json.loads(self._read("summary-2026-01.json"))
        # the impossible date is skipped whatever the month; the two malformed
        # amounts belong to February and are not looked at
        self.assertEqual(summary["skipped"], 1)
        self.assertEqual(summary["payments"], 1)

    def test_outputs_are_deterministic(self):
        run_main("--input", SAMPLE, "--out-dir", self.out, "--month", "2026-02")
        first = (self._read("report-2026-02.csv"), self._read("summary-2026-02.json"))
        run_main("--input", SAMPLE, "--out-dir", self.out, "--month", "2026-02")
        second = (self._read("report-2026-02.csv"), self._read("summary-2026-02.json"))
        self.assertEqual(first, second)
        self.assertEqual(sorted(os.listdir(self.out)),
                         ["report-2026-02.csv", "summary-2026-02.json"])

    def test_report_contains_no_email_addresses(self):
        run_main("--input", SAMPLE, "--out-dir", self.out, "--month", "2026-02")
        for name in os.listdir(self.out):
            self.assertNotIn("@", self._read(name))

    def test_missing_input(self):
        code, out, err = run_main("--input", os.path.join(self._tmp.name, "nope.csv"),
                                  "--out-dir", self.out, "--month", "2026-02")
        self.assertEqual(code, 2)
        self.assertIn("error", err)
        self.assertFalse(os.path.exists(self.out))

    def test_bad_month(self):
        for month in ("2026-2", "2026-13", "February"):
            with self.subTest(month=month):
                code, out, err = run_main("--input", SAMPLE, "--out-dir", self.out,
                                          "--month", month)
                self.assertEqual(code, 2)
                self.assertFalse(os.path.exists(self.out))

    def test_missing_column(self):
        path = os.path.join(self._tmp.name, "bad.csv")
        with open(path, "w") as fh:
            fh.write("payment_id,customer_id,date,amount\nP-1,C1,2026-02-01,5\n")
        code, out, err = run_main("--input", path, "--out-dir", self.out, "--month", "2026-02")
        self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(self.out))

    def test_empty_month_writes_header_only(self):
        path = os.path.join(self._tmp.name, "p.csv")
        with open(path, "w") as fh:
            fh.write(HEADER + "P-1,C1,c1@example.com,2026-02-01,5\n")
        code, out, err = run_main("--input", path, "--out-dir", self.out, "--month", "2025-12")
        self.assertEqual(code, 0)
        self.assertEqual(self._read("report-2025-12.csv"), "customer_id,payments,total_cents\n")
        self.assertEqual(json.loads(self._read("summary-2025-12.json"))["customers"], 0)


if __name__ == "__main__":
    unittest.main()
