import doctest
import unittest

import tsbucket
from tsbucket import (aggregate, bucket_bounds, bucket_index, bucket_start,
                      count_by_bucket, fill_gaps, resample, span)


class BucketIndexTests(unittest.TestCase):
    def test_after_origin(self):
        self.assertEqual(bucket_index(0, 60), 0)
        self.assertEqual(bucket_index(59, 60), 0)
        self.assertEqual(bucket_index(60, 60), 1)
        self.assertEqual(bucket_index(125, 60), 2)
        self.assertEqual(bucket_index(1000, 60, origin=1000), 0)
        self.assertEqual(bucket_index(1061, 60, origin=1000), 1)

    def test_before_origin(self):
        self.assertEqual(bucket_index(-60, 60), -1)
        self.assertEqual(bucket_index(-120, 60), -2)
        self.assertEqual(bucket_index(-600, 60), -10)
        self.assertEqual(bucket_index(940, 60, origin=1000), -1)
        self.assertEqual(bucket_index(-3, 1), -3)

    def test_matches_floor_division_on_window_grid(self):
        for width in (1, 15, 60, 3600):
            for origin in (0, 1000, -250):
                for k in range(-50, 51):
                    ts = origin + k * width
                    with self.subTest(width=width, origin=origin, ts=ts):
                        self.assertEqual(bucket_index(ts, width, origin), k)

    def test_dense_range(self):
        for ts in range(0, 500):
            self.assertEqual(bucket_index(ts, 7), ts // 7)
            self.assertEqual(bucket_index(ts + 40, 7, origin=40), ts // 7)

    def test_invalid_width(self):
        for bad in (0, -5, 1.5, "60", None, True):
            with self.subTest(width=bad):
                with self.assertRaises(ValueError):
                    bucket_index(10, bad)

    def test_non_integer_timestamp(self):
        with self.assertRaises(TypeError):
            bucket_index(1.5, 60)


class BucketBoundsTests(unittest.TestCase):
    def test_bounds(self):
        self.assertEqual(bucket_bounds(0, 60), (0, 60))
        self.assertEqual(bucket_bounds(2, 60), (120, 180))
        self.assertEqual(bucket_bounds(-1, 60), (-60, 0))
        self.assertEqual(bucket_bounds(-1, 60, origin=1000), (940, 1000))

    def test_bounds_contain_timestamp(self):
        for width in (1, 15, 60):
            for origin in (0, 1000):
                for ts in range(origin - 10 * width, origin + 10 * width + 1, width):
                    start, end = bucket_bounds(bucket_index(ts, width, origin), width, origin)
                    with self.subTest(width=width, origin=origin, ts=ts):
                        self.assertLessEqual(start, ts)
                        self.assertLess(ts, end)
        for ts in range(0, 400):
            start, end = bucket_bounds(bucket_index(ts, 15), 15)
            self.assertTrue(start <= ts < end)

    def test_bucket_start(self):
        self.assertEqual(bucket_start(125, 60), 120)
        self.assertEqual(bucket_start(1000, 60, origin=1000), 1000)
        self.assertEqual(bucket_start(-120, 60), -120)


class AggregateTests(unittest.TestCase):
    def test_sum_default(self):
        self.assertEqual(aggregate([(5, 1), (65, 2), (10, 3)], 60), {0: 4, 1: 2})

    def test_values_are_ordered_by_timestamp(self):
        events = [(70, "c"), (61, "a"), (61, "b"), (5, "z")]
        self.assertEqual(aggregate(events, 60, fn=list), {0: ["z"], 1: ["a", "b", "c"]})

    def test_origin_and_earlier_events(self):
        events = [(1000, 1), (1059, 2), (940, 4), (880, 8)]
        self.assertEqual(aggregate(events, 60, origin=1000), {-2: 8, -1: 4, 0: 3})

    def test_empty(self):
        self.assertEqual(aggregate([], 60), {})
        self.assertEqual(count_by_bucket([], 60), {})

    def test_generator_input_and_custom_fn(self):
        events = ((ts, ts) for ts in (1, 2, 3, 100))
        self.assertEqual(aggregate(events, 10, fn=max), {0: 3, 10: 100})

    def test_count_by_bucket(self):
        self.assertEqual(count_by_bucket([1, 2, 61, 59, 180], 60), {0: 3, 1: 1, 3: 1})

    def test_invalid_width(self):
        with self.assertRaises(ValueError):
            aggregate([(1, 1)], 0)


class FillAndResampleTests(unittest.TestCase):
    def test_fill_gaps(self):
        self.assertEqual(fill_gaps({3: 7, 1: 2}), [(1, 2), (2, 0), (3, 7)])
        self.assertEqual(fill_gaps({-2: 1, 1: 5}, default=None),
                         [(-2, 1), (-1, None), (0, None), (1, 5)])
        self.assertEqual(fill_gaps({4: 9}), [(4, 9)])
        self.assertEqual(fill_gaps({}), [])

    def test_resample(self):
        self.assertEqual(resample([(5, 1), (130, 2)], 60), [(0, 1), (60, 0), (120, 2)])
        self.assertEqual(resample([(1130, 2), (1005, 1), (1010, 4)], 60, origin=1000),
                         [(1000, 5), (1060, 0), (1120, 2)])
        self.assertEqual(resample([], 60), [])

    def test_span(self):
        self.assertEqual(span([(5, 1), (130, 2)], 60), (0, 180))
        self.assertIsNone(span([], 60))


def load_tests(loader, tests, ignore):
    tests.addTests(doctest.DocTestSuite(tsbucket))
    return tests


if __name__ == "__main__":
    unittest.main()
