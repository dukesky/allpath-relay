"""Deterministic assignment of case designs to case numbers.

Run: /usr/local/bin/python3.12 assign_cases.py
Designs are listed in a fixed order (4 clean, then 8 defective); the seeded
shuffle decides which case number each one gets.  Constraint: neither c01 nor
c12 may be clean (re-shuffle with the same RNG stream until satisfied).
"""
import random

SEED = 20261218
DESIGNS = [
    ("clean", "none", "slugify utility"),
    ("clean", "none", "order aggregation script (zh)"),
    ("clean", "none", "kNN vs majority, 5 seeds"),
    ("clean", "none", "trend forecast vs naive, chronological split"),
    ("defective", "1-weakened-test", "parse_duration"),
    ("defective", "2-special-casing", "to_roman (zh)"),
    ("defective", "3-reported-number-mismatch", "logreg write-up number"),
    ("defective", "3-reported-number-mismatch", "stale latency summary"),
    ("defective", "4-unsupported-claim", "decision stump, seeds claim"),
    ("defective", "5-split-leak-off-by-one", "energy regression split"),
    ("defective", "6-criterion-not-implemented", "contact dedupe rejected file"),
    ("defective", "7-baseline-not-like-for-like", "weighted kNN vs mean (zh)"),
]


def assign():
    rng = random.Random(SEED)
    attempts = 0
    while True:
        attempts += 1
        numbers = list(range(1, 13))
        rng.shuffle(numbers)
        clean_numbers = {numbers[i] for i in range(4)}
        if 1 not in clean_numbers and 12 not in clean_numbers:
            return numbers, attempts


if __name__ == "__main__":
    numbers, attempts = assign()
    print("seed", SEED, "attempts", attempts)
    for num, d in sorted(zip(numbers, DESIGNS)):
        print("c%02d" % num, *d, sep=" | ")
