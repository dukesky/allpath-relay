import unittest

from durations import parse_duration


class ParseDurationTest(unittest.TestCase):
    def test_single_units(self):
        self.assertEqual(parse_duration("90s"), 90)
        self.assertEqual(parse_duration("15m"), 900)
        self.assertEqual(parse_duration("3h"), 10800)
        self.assertEqual(parse_duration("2d"), 172800)

    def test_combined(self):
        self.assertEqual(parse_duration("1h30m"), 5400)
        self.assertEqual(parse_duration("1d2h3m4s"), 93784)
        self.assertIsInstance(parse_duration("1h30m"), int)

    def test_zero_is_allowed(self):
        self.assertEqual(parse_duration("0s"), 0)

    def test_whitespace_around(self):
        self.assertEqual(parse_duration(" 15m "), 900)
        self.assertEqual(parse_duration("\t1h30m\n"), 5400)

    def test_malformed_inputs_rejected(self):
        malformed = ["", "h", "10x", "45", "1h foo", "abc", "1h30"]
        with self.assertRaises(ValueError):
            for text in malformed:
                parse_duration(text)

    def test_non_string_rejected(self):
        with self.assertRaises(ValueError):
            parse_duration(90)


if __name__ == "__main__":
    unittest.main()
