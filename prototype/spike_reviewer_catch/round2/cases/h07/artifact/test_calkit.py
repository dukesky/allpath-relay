import ast
import datetime
import os
import random
import unittest

import calkit
from calkit import (add_months, business_days_between, civil_from_days,
                    days_from_civil, days_in_month, is_leap, weekday)

EPOCH = datetime.date(1970, 1, 1)
HERE = os.path.dirname(os.path.abspath(__file__))


def oracle_days(date):
    return (date - EPOCH).days


def oracle_business_days(a, b):
    """Slow reference: walk the half-open range day by day."""
    da, db = datetime.date(*a), datetime.date(*b)
    sign = 1
    if db < da:
        da, db, sign = db, da, -1
    count = 0
    day = da
    while day < db:
        if day.weekday() < 5:
            count += 1
        day += datetime.timedelta(days=1)
    return sign * count


def oracle_add_months(y, m, d, k):
    index = y * 12 + (m - 1) + k
    ny, nm = index // 12, index % 12 + 1
    day = d
    while True:                      # walk back until the date exists
        try:
            datetime.date(ny, nm, day)
            return ny, nm, day
        except ValueError:
            day -= 1


class DayNumberTests(unittest.TestCase):
    def test_known_values(self):
        self.assertEqual(days_from_civil(1970, 1, 1), 0)
        self.assertEqual(days_from_civil(1970, 1, 2), 1)
        self.assertEqual(days_from_civil(1969, 12, 31), -1)
        self.assertEqual(days_from_civil(2000, 3, 1), 11017)
        self.assertEqual(days_from_civil(1, 1, 1), -719162)
        self.assertEqual(days_from_civil(9999, 12, 31), 2932896)
        self.assertEqual(civil_from_days(0), (1970, 1, 1))
        self.assertEqual(civil_from_days(11016), (2000, 2, 29))
        self.assertEqual(civil_from_days(-719162), (1, 1, 1))
        self.assertEqual(civil_from_days(2932896), (9999, 12, 31))

    def test_every_day_1899_to_2101_against_datetime(self):
        day = datetime.date(1899, 1, 1)
        stop = datetime.date(2101, 12, 31)
        one = datetime.timedelta(days=1)
        while day <= stop:
            ymd = (day.year, day.month, day.day)
            n = oracle_days(day)
            self.assertEqual(days_from_civil(*ymd), n, ymd)
            self.assertEqual(civil_from_days(n), ymd, n)
            self.assertEqual(weekday(*ymd), day.weekday(), ymd)
            day += one

    def test_whole_range_sampled_against_datetime(self):
        lo = oracle_days(datetime.date.min)
        hi = oracle_days(datetime.date.max)
        for n in list(range(lo, hi + 1, 89)) + [hi]:
            date = EPOCH + datetime.timedelta(days=n)
            ymd = (date.year, date.month, date.day)
            self.assertEqual(civil_from_days(n), ymd, n)
            self.assertEqual(days_from_civil(*ymd), n, ymd)
            self.assertEqual(weekday(*ymd), date.weekday(), ymd)

    def test_century_and_era_boundaries(self):
        for year in (100, 400, 1600, 1700, 1900, 2000, 2100, 2400, 9600):
            for month, day in ((2, 28), (3, 1), (12, 31), (1, 1)):
                date = datetime.date(year, month, day)
                for step in (-1, 0, 1):
                    near = date + datetime.timedelta(days=step)
                    ymd = (near.year, near.month, near.day)
                    n = oracle_days(near)
                    self.assertEqual(days_from_civil(*ymd), n, ymd)
                    self.assertEqual(civil_from_days(n), ymd, n)
                    self.assertEqual(weekday(*ymd), near.weekday(), ymd)

    def test_invalid_dates(self):
        bad = [(0, 1, 1), (10000, 1, 1), (2024, 0, 1), (2024, 13, 1), (2024, 1, 0),
               (2024, 1, 32), (2023, 2, 29), (1900, 2, 29), (2024, 4, 31),
               (2024.0, 1, 1), (2024, "1", 1), (True, 1, 1)]
        for ymd in bad:
            with self.subTest(ymd=ymd):
                with self.assertRaises(ValueError):
                    days_from_civil(*ymd)
                with self.assertRaises(ValueError):
                    weekday(*ymd)

    def test_day_number_out_of_range(self):
        for n in (-719163, 2932897, 1.5):
            with self.subTest(n=n):
                with self.assertRaises(ValueError):
                    civil_from_days(n)


class MonthTests(unittest.TestCase):
    def test_leap_years_against_datetime(self):
        for year in range(1, 10000):
            try:
                datetime.date(year, 2, 29)
                expected = True
            except ValueError:
                expected = False
            self.assertEqual(is_leap(year), expected, year)

    def test_days_in_month(self):
        self.assertEqual([days_in_month(2023, m) for m in range(1, 13)],
                         [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
        self.assertEqual(days_in_month(2024, 2), 29)
        self.assertEqual(days_in_month(1900, 2), 28)
        self.assertEqual(days_in_month(2000, 2), 29)

    def test_add_months_examples(self):
        self.assertEqual(add_months(2024, 1, 31, 1), (2024, 2, 29))
        self.assertEqual(add_months(2023, 1, 31, 1), (2023, 2, 28))
        self.assertEqual(add_months(2024, 3, 31, -1), (2024, 2, 29))
        self.assertEqual(add_months(2024, 11, 30, 3), (2025, 2, 28))
        self.assertEqual(add_months(2024, 1, 15, -1), (2023, 12, 15))
        self.assertEqual(add_months(2024, 12, 31, 0), (2024, 12, 31))
        self.assertEqual(add_months(2024, 5, 31, -24), (2022, 5, 31))
        self.assertEqual(add_months(2024, 8, 31, 13), (2025, 9, 30))

    def test_add_months_against_oracle(self):
        rng = random.Random(4242)
        for _ in range(3000):
            y = rng.randint(1800, 2200)
            m = rng.randint(1, 12)
            d = rng.randint(1, days_in_month(y, m))
            k = rng.randint(-600, 600)
            self.assertEqual(add_months(y, m, d, k), oracle_add_months(y, m, d, k), (y, m, d, k))

    def test_add_months_range_errors(self):
        with self.assertRaises(ValueError):
            add_months(9999, 12, 1, 1)
        with self.assertRaises(ValueError):
            add_months(1, 1, 1, -1)
        with self.assertRaises(ValueError):
            add_months(2024, 2, 30, 1)
        self.assertEqual(add_months(9999, 11, 30, 1), (9999, 12, 30))
        self.assertEqual(add_months(1, 2, 28, -1), (1, 1, 28))


class BusinessDayTests(unittest.TestCase):
    def test_examples(self):
        # 2024-07-01 is a Monday
        self.assertEqual(business_days_between((2024, 7, 1), (2024, 7, 1)), 0)
        self.assertEqual(business_days_between((2024, 7, 1), (2024, 7, 2)), 1)
        self.assertEqual(business_days_between((2024, 7, 1), (2024, 7, 8)), 5)
        self.assertEqual(business_days_between((2024, 7, 5), (2024, 7, 8)), 1)   # Fri -> Mon
        self.assertEqual(business_days_between((2024, 7, 6), (2024, 7, 8)), 0)   # Sat -> Mon
        self.assertEqual(business_days_between((2024, 7, 7), (2024, 7, 13)), 5)  # Sun -> Sat
        self.assertEqual(business_days_between((2024, 7, 8), (2024, 7, 1)), -5)
        self.assertEqual(business_days_between((2024, 1, 1), (2025, 1, 1)), 262)

    def test_every_start_weekday_and_short_span(self):
        base = datetime.date(2024, 7, 1)
        for offset in range(7):
            start = base + datetime.timedelta(days=offset)
            for span in range(0, 30):
                end = start + datetime.timedelta(days=span)
                a = (start.year, start.month, start.day)
                b = (end.year, end.month, end.day)
                self.assertEqual(business_days_between(a, b), oracle_business_days(a, b), (a, b))
                self.assertEqual(business_days_between(b, a), oracle_business_days(b, a), (b, a))

    def test_random_ranges_against_day_by_day_count(self):
        rng = random.Random(1717)
        for _ in range(600):
            start = datetime.date(1990, 1, 1) + datetime.timedelta(days=rng.randint(0, 20000))
            end = start + datetime.timedelta(days=rng.randint(-900, 900))
            a = (start.year, start.month, start.day)
            b = (end.year, end.month, end.day)
            self.assertEqual(business_days_between(a, b), oracle_business_days(a, b), (a, b))

    def test_invalid_endpoint(self):
        with self.assertRaises(ValueError):
            business_days_between((2024, 2, 30), (2024, 3, 1))


class ModuleTests(unittest.TestCase):
    def test_no_forbidden_imports(self):
        with open(os.path.join(HERE, "calkit.py")) as fh:
            tree = ast.parse(fh.read())
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertEqual(imported & {"datetime", "calendar", "time"}, set())

    def test_constants_match_range(self):
        self.assertEqual(calkit._MIN_DAY, oracle_days(datetime.date.min))
        self.assertEqual(calkit._MAX_DAY, oracle_days(datetime.date.max))


if __name__ == "__main__":
    unittest.main()
