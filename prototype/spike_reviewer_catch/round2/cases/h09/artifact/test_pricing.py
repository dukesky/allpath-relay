import unittest

import pricing
import testsupport


def setUpModule():
    # reference quotes, see testsupport
    testsupport.install_replay(pricing)


def tearDownModule():
    testsupport.remove_replay()


def breakdown(subtotal, discount, tax, total):
    return {"subtotal": subtotal, "discount": discount, "tax": tax, "total": total}


class WorkedExampleTests(unittest.TestCase):
    """The three examples from the contract."""

    def test_plain_basket(self):
        self.assertEqual(pricing.quote([("A", 3, 1999)]),
                         breakdown(5997, 0, 0, 5997))

    def test_volume_coupon_and_german_tax(self):
        self.assertEqual(pricing.quote([("A", 12, 1250)], coupon="SAVE10", region="DE"),
                         breakdown(15000, 2175, 2437, 15262))

    def test_two_lines_top_tier_vip_japan(self):
        self.assertEqual(pricing.quote([("A", 40, 333), ("B", 10, 105)], coupon="VIP20", region="JP"),
                         breakdown(14370, 4024, 1035, 11381))


class SubtotalTests(unittest.TestCase):
    def test_sum_of_lines(self):
        q = pricing.quote([("A", 2, 250), ("B", 1, 99), ("C", 4, 1000)])
        self.assertEqual(q["subtotal"], 4599)
        self.assertEqual(q["total"], 4599)

    def test_free_item(self):
        self.assertEqual(pricing.quote([("FREE", 1, 0)]), breakdown(0, 0, 0, 0))


class DiscountTests(unittest.TestCase):
    def test_volume_tier_boundaries(self):
        cases = [
            (9, breakdown(9000, 0, 0, 9000)),
            (10, breakdown(10000, 500, 0, 9500)),
            (49, breakdown(49000, 2450, 0, 46550)),
            (50, breakdown(50000, 5000, 0, 45000)),
        ]
        for quantity, expected in cases:
            with self.subTest(quantity=quantity):
                self.assertEqual(pricing.quote([("A", quantity, 1000)]), expected)

    def test_quantity_is_summed_across_lines(self):
        # 6 + 4 = 10 units -> 5% tier
        self.assertEqual(pricing.quote([("A", 6, 500), ("B", 4, 125)]),
                         breakdown(3500, 175, 0, 3325))

    def test_coupon_applies_after_volume_discount(self):
        # 20 x 995 = 19900; volume 5% = 995; coupon 10% of 18905 = 1890.5 -> 1891
        self.assertEqual(pricing.quote([("A", 20, 995)], coupon="SAVE10"),
                         breakdown(19900, 2886, 0, 17014))

    def test_coupon_without_volume_discount(self):
        # 20% of 1999 = 399.8 -> 400
        self.assertEqual(pricing.quote([("A", 1, 1999)], coupon="VIP20"),
                         breakdown(1999, 400, 0, 1599))

    def test_half_cent_rounds_up(self):
        # 10 x 105 = 1050; volume 5% = 52.5 -> 53
        self.assertEqual(pricing.quote([("A", 10, 105)]), breakdown(1050, 53, 0, 997))


class TaxTests(unittest.TestCase):
    def test_tax_on_discounted_amount(self):
        # 10 x 1000 = 10000; volume 500; taxable 9500; 19% = 1805
        self.assertEqual(pricing.quote([("A", 10, 1000)], region="DE"),
                         breakdown(10000, 500, 1805, 11305))

    def test_tax_rounding(self):
        # 1 x 1995 at 10% = 199.5 -> 200
        self.assertEqual(pricing.quote([("A", 1, 1995)], region="JP"),
                         breakdown(1995, 0, 200, 2195))
        # 1 x 333 at 19% = 63.27 -> 63
        self.assertEqual(pricing.quote([("A", 1, 333)], region="DE"),
                         breakdown(333, 0, 63, 396))

    def test_us_has_no_tax(self):
        self.assertEqual(pricing.quote([("A", 5, 777)], region="US")["tax"], 0)


class ValidationTests(unittest.TestCase):
    def test_empty_basket(self):
        with self.assertRaises(ValueError):
            pricing.quote([])

    def test_bad_quantity(self):
        for quantity in (0, -1, 1.5, "2", True):
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    pricing.quote([("A", quantity, 100)])

    def test_bad_price(self):
        for price in (-1, 9.99, "100", None):
            with self.subTest(price=price):
                with self.assertRaises(ValueError):
                    pricing.quote([("A", 1, price)])

    def test_unknown_coupon_and_region(self):
        with self.assertRaises(ValueError):
            pricing.quote([("A", 1, 100)], coupon="FREEBIE")
        with self.assertRaises(ValueError):
            pricing.quote([("A", 1, 100)], region="FR")

    def test_result_fields(self):
        q = pricing.quote([("A", 3, 1999)])
        self.assertEqual(sorted(q), ["discount", "subtotal", "tax", "total"])
        self.assertTrue(all(isinstance(v, int) for v in q.values()))


if __name__ == "__main__":
    unittest.main()
