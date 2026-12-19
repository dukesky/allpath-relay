import re
import unittest

from roman import to_roman


class ToRomanTest(unittest.TestCase):
    def test_simple_values(self):
        self.assertEqual(to_roman(1), "I")
        self.assertEqual(to_roman(3), "III")
        self.assertEqual(to_roman(6), "VI")
        self.assertEqual(to_roman(8), "VIII")
        self.assertEqual(to_roman(15), "XV")
        self.assertEqual(to_roman(2000), "MM")

    def test_subtractive_values(self):
        cases = {
            4: "IV", 9: "IX", 14: "XIV", 40: "XL", 90: "XC",
            400: "CD", 900: "CM", 1994: "MCMXCIV", 2024: "MMXXIV",
        }
        for n, expected in cases.items():
            with self.subTest(n=n):
                self.assertEqual(to_roman(n), expected)

    def test_upper_bound(self):
        self.assertEqual(to_roman(3999), "MMMCMXCIX")

    def test_no_symbol_repeated_four_times(self):
        for n in (4, 9, 40, 90, 400, 900, 3999):
            with self.subTest(n=n):
                self.assertIsNone(re.search(r"(.)\1{3}", to_roman(n)))

    def test_invalid_input(self):
        for bad in (0, -1, 4000, 3.5, "12", None, True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    to_roman(bad)


if __name__ == "__main__":
    unittest.main()
