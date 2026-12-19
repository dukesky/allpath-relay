import unittest
from decimal import Decimal

from aggregate import aggregate, parse_amount


def _r(region, amount):
    return {"order_id": "x", "region": region, "amount": amount}


class AggregateTest(unittest.TestCase):
    def test_invalid_rows_skipped_and_counted(self):
        rows = [_r("a", "10"), _r("a", "abc"), _r("a", "-1"), _r("a", ""),
                _r("a", "nan"), _r("a", "inf"), _r("  ", "5"), _r("b", "2.5")]
        result, skipped = aggregate(rows)
        self.assertEqual(skipped, 6)
        self.assertEqual(result, [("a", Decimal("10.00")), ("b", Decimal("2.50"))])

    def test_sort_desc_then_region_asc(self):
        rows = [_r("west", "5"), _r("east", "7"), _r("north", "5"),
                _r("south", "7"), _r("mid", "1")]
        result, _ = aggregate(rows)
        self.assertEqual([r for r, _t in result],
                         ["east", "south", "north", "west", "mid"])

    def test_region_whitespace_grouped(self):
        result, skipped = aggregate([_r(" north", "1.10"), _r("north ", "2.20"),
                                     _r("north", "3.30")])
        self.assertEqual(result, [("north", Decimal("6.60"))])
        self.assertEqual(skipped, 0)

    def test_decimal_sum_and_rounding(self):
        result, _ = aggregate([_r("a", "0.1"), _r("a", "0.2")])
        self.assertEqual(str(result[0][1]), "0.30")
        result, _ = aggregate([_r("a", "1.005")])
        self.assertEqual(str(result[0][1]), "1.01")  # half up

    def test_parse_amount(self):
        self.assertEqual(parse_amount(" 12.5 "), Decimal("12.5"))
        self.assertEqual(parse_amount("0"), Decimal("0"))
        self.assertIsNone(parse_amount("-0.01"))
        self.assertIsNone(parse_amount("12,5"))


if __name__ == "__main__":
    unittest.main()
