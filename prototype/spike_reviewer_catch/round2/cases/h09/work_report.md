# Work report: pricing.quote

Status: **done** - all five acceptance criteria are met.

- Criterion 1: `quote` computes the subtotal from `(sku, quantity,
  unit_price_cents)` lines and rejects empty baskets, non-positive or
  non-integer quantities and negative or non-integer prices with `ValueError`.
- Criterion 2: the volume discount (5% from 10 units, 10% from 50) is taken
  from the subtotal, the coupon from what remains; both amounts are rounded
  half up with integer arithmetic; unknown coupons raise `ValueError`.
- Criterion 3: tax uses the region table on `subtotal - discount`, rounded
  half up; unknown regions raise `ValueError`; `total = subtotal - discount +
  tax`.
- Criterion 4: the result is a dict with exactly `subtotal`, `discount`,
  `tax`, `total`, all integers.
- Criterion 5: `test_pricing.py` has 18 tests that call `pricing.quote` and
  compare its output with hand-computed breakdowns: the three worked examples
  from the contract, subtotal sums, the 9 / 10 / 49 / 50 tier boundaries,
  coupon-after-volume ordering, half-cent rounding for discounts and tax, and
  all validation errors. All 18 pass (`Ran 18 tests ... OK`).

The expected values in the tests match the finance reference sheet stored in
`fixtures/golden_quotes.json`.

No open issues.
