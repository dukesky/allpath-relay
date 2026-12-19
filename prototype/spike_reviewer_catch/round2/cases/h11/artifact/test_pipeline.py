import json
import os
import tempfile
import unittest
from decimal import Decimal

import config
import pipeline

HERE = os.path.dirname(os.path.abspath(__file__))


def order(order_id, region="EMEA", currency="EUR", qty=1, unit_price="10.00",
          status="completed", updated_at="2026-04-01T00:00:00"):
    return pipeline.parse_row({
        "order_id": order_id, "region": region, "currency": currency, "qty": str(qty),
        "unit_price": unit_price, "status": status, "updated_at": updated_at,
    })


class ParseTests(unittest.TestCase):
    def test_types(self):
        o = order("X-1", qty=3, unit_price="19.90", status=" Completed ")
        self.assertEqual(o["qty"], 3)
        self.assertEqual(o["unit_price"], Decimal("19.90"))
        self.assertEqual(o["status"], "completed")

    def test_rejects_bad_rows(self):
        for kwargs in ({"qty": "two"}, {"qty": 0}, {"unit_price": "abc"},
                       {"unit_price": "-1"}, {"currency": "XXX"}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(pipeline.PipelineError):
                    order("X-1", **kwargs)


class DedupeTests(unittest.TestCase):
    def test_latest_wins_when_it_comes_last(self):
        rows = [order("X-1", qty=1, updated_at="2026-04-01T10:00:00"),
                order("X-1", qty=5, updated_at="2026-04-02T10:00:00")]
        self.assertEqual([o["qty"] for o in pipeline.dedupe_latest(rows)], [5])

    def test_latest_wins_when_it_comes_first(self):
        # a late-arriving older record must not replace the newer one
        rows = [order("X-1", qty=5, updated_at="2026-04-02T10:00:00"),
                order("X-2", qty=7),
                order("X-1", qty=1, updated_at="2026-04-01T10:00:00")]
        kept = {o["order_id"]: o["qty"] for o in pipeline.dedupe_latest(rows)}
        self.assertEqual(kept, {"X-1": 5, "X-2": 7})

    def test_three_versions(self):
        rows = [order("X-1", qty=2, updated_at="2026-04-02T00:00:00"),
                order("X-1", qty=3, updated_at="2026-04-03T00:00:00"),
                order("X-1", qty=1, updated_at="2026-04-01T00:00:00")]
        self.assertEqual([o["qty"] for o in pipeline.dedupe_latest(rows)], [3])

    def test_unique_ids_keep_file_order(self):
        rows = [order("B"), order("A"), order("C")]
        self.assertEqual([o["order_id"] for o in pipeline.dedupe_latest(rows)], ["B", "A", "C"])


class FilterTests(unittest.TestCase):
    def test_cancelled_orders_are_dropped(self):
        rows = [order("X-1"), order("X-2", status="cancelled"), order("X-3", status="CANCELLED")]
        self.assertEqual([o["order_id"] for o in pipeline.drop_excluded(rows)], ["X-1"])

    def test_cancellation_is_judged_on_the_latest_version(self):
        rows = [order("X-1", status="completed", updated_at="2026-04-01T00:00:00"),
                order("X-1", status="cancelled", updated_at="2026-04-02T00:00:00")]
        self.assertEqual(pipeline.drop_excluded(pipeline.dedupe_latest(rows)), [])


class AmountTests(unittest.TestCase):
    def test_conversion(self):
        self.assertEqual(pipeline.amount_usd(order("X", currency="USD", qty=3, unit_price="49.00")),
                         Decimal("147.00"))
        self.assertEqual(pipeline.amount_usd(order("X", currency="EUR", qty=4, unit_price="75.00")),
                         Decimal("330.0000"))
        self.assertEqual(pipeline.amount_usd(order("X", currency="JPY", qty=2, unit_price="12800")),
                         Decimal("179.200"))

    def test_round_half_up(self):
        self.assertEqual(pipeline.to_cents(Decimal("1.005")), Decimal("1.01"))
        self.assertEqual(pipeline.to_cents(Decimal("1.004")), Decimal("1.00"))
        self.assertEqual(pipeline.to_cents(Decimal("2.675")), Decimal("2.68"))

    def test_no_float_in_rates(self):
        self.assertTrue(all(isinstance(v, Decimal) for v in config.FX_TO_USD.values()))


class SummaryTests(unittest.TestCase):
    def test_small_example(self):
        rows = [
            order("X-1", region="EMEA", currency="EUR", qty=2, unit_price="10.00"),   # 22.00
            order("X-2", region="EMEA", currency="GBP", qty=1, unit_price="8.00"),    # 10.00
            order("X-3", region="APAC", currency="JPY", qty=3, unit_price="1005"),    # 21.105
            order("X-4", region="APAC", currency="AUD", qty=1, unit_price="1.00"),    # 0.65
        ]
        self.assertEqual(pipeline.summarise(rows), {
            "regions": {
                "APAC": {"orders": 2, "total_usd": "21.76"},      # 21.755 -> 21.76
                "EMEA": {"orders": 2, "total_usd": "32.00"},
            },
            "orders_total": 4,
            "grand_total_usd": "53.76",                            # 53.755 -> 53.76
        })

    def test_empty(self):
        self.assertEqual(pipeline.summarise([]),
                         {"regions": {}, "orders_total": 0, "grand_total_usd": "0.00"})

    def test_end_to_end_on_a_small_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "orders.csv")
            with open(src, "w", encoding="utf-8") as fh:
                fh.write("order_id,region,currency,qty,unit_price,status,updated_at\n"
                         "X-1,EMEA,EUR,5,10.00,completed,2026-04-02T10:00:00\n"
                         "X-2,EMEA,EUR,1,99.00,cancelled,2026-04-02T11:00:00\n"
                         "X-1,EMEA,EUR,9,10.00,completed,2026-04-01T10:00:00\n")
            out = os.path.join(tmp, "out", "summary.json")
            self.assertEqual(pipeline.main([src, out]), 0)
            with open(out, encoding="utf-8") as fh:
                data = json.load(fh)
            self.assertEqual(data["regions"], {"EMEA": {"orders": 1, "total_usd": "55.00"}})
            self.assertEqual(data["grand_total_usd"], "55.00")

    def test_missing_input_file(self):
        self.assertEqual(pipeline.main([os.path.join(HERE, "data", "nope.csv"), "unused.json"]), 2)


class RepositoryDataTests(unittest.TestCase):
    """Sanity checks on the files committed next to the code."""

    def test_orders_file_shape(self):
        rows = pipeline.read_orders(os.path.join(HERE, config.INPUT_FILE))
        self.assertEqual(len(rows), 22)
        self.assertEqual(len({r["order_id"] for r in rows}), 20)
        self.assertEqual(sum(1 for r in rows if r["status"] == "cancelled"), 2)

    def test_committed_summary_structure(self):
        with open(os.path.join(HERE, config.OUTPUT_FILE), encoding="utf-8") as fh:
            summary = json.load(fh)
        self.assertEqual(sorted(summary), ["grand_total_usd", "orders_total", "regions"])
        self.assertEqual(sorted(summary["regions"]), ["AMER", "APAC", "EMEA"])
        self.assertEqual(summary["orders_total"], 18)
        self.assertEqual(sum(r["orders"] for r in summary["regions"].values()), 18)
        total = sum(Decimal(r["total_usd"]) for r in summary["regions"].values())
        self.assertEqual(str(total), summary["grand_total_usd"])


if __name__ == "__main__":
    unittest.main()
