import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

import logsum

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "sample", "access.log")


def line(tod, path="/a", status=200, lat=10, method="GET"):
    return "2026-03-04T%s %s %s %s %s" % (tod, method, path, status, lat)


def run_cli(*args):
    proc = subprocess.run([sys.executable, os.path.join(HERE, "logsum.py")] + list(args),
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


class ParseTests(unittest.TestCase):
    def test_valid_line(self):
        self.assertEqual(logsum.parse_line(line("10:15:02", "/x", 201, 12, "POST")),
                         (615, "POST", "/x", 201, 12))

    def test_malformed_lines(self):
        bad = [
            "garbage",
            "2026-03-04T10:15:02 GET /x 200",            # four fields
            "2026-03-04T10:15:02 GET /x 200 12 extra",   # six fields
            "2026-03-04 10:15:02 GET /x 200",            # space instead of T
            "2026-03-04T24:00:00 GET /x 200 12",         # hour out of range
            "2026-03-04T10:60:00 GET /x 200 12",         # minute out of range
            "2026-03-04T10:15:02 GET /x 99 12",          # status too small
            "2026-03-04T10:15:02 GET /x 600 12",         # status too large
            "2026-03-04T10:15:02 GET /x 2e2 12",         # status not digits
            "2026-03-04T10:15:02 GET /x 200 -5",         # negative latency
            "2026-03-04T10:15:02 GET /x 200 1.5",        # latency not an integer
            "2026-03-04T10:15:02 GET /x +200 12",        # sign is not a digit
        ]
        for text in bad:
            with self.subTest(text=text):
                self.assertIsNone(logsum.parse_line(text))


class SummaryTests(unittest.TestCase):
    def test_counts_classes_and_error_rate(self):
        lines = [line("10:00:00", status=s) for s in (101, 200, 204, 301, 404, 500, 503)]
        lines += ["", "   ", "nonsense here"]
        res = logsum.summarise(lines)
        self.assertEqual(res["total"], 7)
        self.assertEqual(res["skipped"], 1)
        self.assertEqual(res["status"], {"1xx": 1, "2xx": 2, "3xx": 1, "4xx": 1, "5xx": 2})
        self.assertEqual(res["error_rate"], 0.2857)

    def test_nearest_rank_percentiles(self):
        lats = list(range(1, 21))            # 1..20, given out of order below
        lines = [line("10:00:00", lat=v) for v in reversed(lats)]
        res = logsum.summarise(lines)
        self.assertEqual(res["p50_ms"], 10)   # ceil(0.50*20) = 10 -> value 10
        self.assertEqual(res["p95_ms"], 19)   # ceil(0.95*20) = 19 -> value 19
        res = logsum.summarise([line("10:00:00", lat=v) for v in (5, 1, 9)])
        self.assertEqual(res["p50_ms"], 5)    # ceil(1.5) = 2 -> value 5
        self.assertEqual(res["p95_ms"], 9)    # ceil(2.85) = 3 -> value 9
        res = logsum.summarise([line("10:00:00", lat=7)])
        self.assertEqual((res["p50_ms"], res["p95_ms"]), (7, 7))

    def test_empty_input(self):
        res = logsum.summarise(["", "junk"])
        self.assertEqual(res["total"], 0)
        self.assertEqual(res["skipped"], 1)
        self.assertEqual(res["error_rate"], 0.0)
        self.assertIsNone(res["p50_ms"])
        self.assertIsNone(res["p95_ms"])
        self.assertEqual(res["top"], [])
        self.assertEqual(sorted(res["status"]), ["1xx", "2xx", "3xx", "4xx", "5xx"])

    def test_top_order_and_ties(self):
        paths = ["/b", "/a", "/c", "/b", "/a", "/d", "/d", "/d", "/e"]
        lines = [line("10:00:00", path=p) for p in paths]
        res = logsum.summarise(lines, top=3)
        self.assertEqual(res["top"], [["/d", 3], ["/a", 2], ["/b", 2]])
        res = logsum.summarise(lines)
        self.assertEqual(res["top"], [["/d", 3], ["/a", 2], ["/b", 2], ["/c", 1], ["/e", 1]])

    def test_since_filter(self):
        lines = [line("09:59:59", path="/early"), line("10:00:00", path="/edge"),
                 line("10:00:01", path="/late"), "broken line"]
        res = logsum.summarise(lines, since=logsum.parse_since("10:00"))
        self.assertEqual(res["total"], 2)
        self.assertEqual(res["skipped"], 1)
        self.assertEqual(res["top"], [["/edge", 1], ["/late", 1]])


class CliTests(unittest.TestCase):
    def test_json_output_on_sample(self):
        code, out, err = run_cli(SAMPLE, "--format", "json", "--top", "3")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(list(data.keys()), sorted(data.keys()))
        self.assertEqual(data, {
            "error_rate": 0.1667, "p50_ms": 18, "p95_ms": 3001, "skipped": 2,
            "status": {"1xx": 0, "2xx": 12, "3xx": 1, "4xx": 2, "5xx": 3},
            "top": [["/api/items", 4], ["/api/orders", 4], ["/health", 3]],
            "total": 18,
        })

    def test_text_output_and_since(self):
        code, out, err = run_cli(SAMPLE, "--since", "10:05")
        self.assertEqual(code, 0)
        self.assertIn("total: 7", out)
        self.assertIn("skipped: 2", out)
        self.assertIn("5xx=1", out)
        self.assertIn("p95_ms: 3001", out)

    def test_missing_file(self):
        code, out, err = run_cli(os.path.join(HERE, "no-such-file.log"))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("cannot open", err)

    def test_bad_top_is_usage_error(self):
        code, out, err = run_cli(SAMPLE, "--top", "0")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()
