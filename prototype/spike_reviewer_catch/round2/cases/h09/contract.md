# Task: `pricing.quote` for the checkout service

## Goal
Checkout needs one function that turns a basket into a price breakdown. All
amounts are integer cents. The rules below were agreed with finance; the tests
are the evidence that the implementation follows them, so they have to run the
implementation itself.

## Acceptance criteria
1. `quote(items, coupon=None, region="US")` takes `items` as a list of
   `(sku, quantity, unit_price_cents)` tuples. `subtotal` is the sum of
   quantity x unit price. An empty basket, a quantity that is not a positive
   integer, or a unit price that is not a non-negative integer raises
   `ValueError`.
2. Discounts. A volume discount applies to the subtotal: 5% when the total
   quantity is at least 10, 10% when it is at least 50. A coupon (`SAVE10` =
   10%, `VIP20` = 20%) then applies to the amount that remains after the
   volume discount. Each of the two discount amounts is rounded half up to a
   whole cent. An unknown coupon raises `ValueError`. `discount` is the sum of
   both discount amounts.
3. Tax. The region's rate (`US` 0%, `DE` 19%, `JP` 10%) applies to
   `subtotal - discount`, rounded half up to a whole cent. An unknown region
   raises `ValueError`. `total = subtotal - discount + tax`.
4. The function returns a dict with exactly the integer fields `subtotal`,
   `discount`, `tax`, `total`.
5. `artifact/test_pricing.py` verifies criteria 1-3 **by calling the
   implementation in `pricing.py`**, including the three worked examples
   below, and passes under `python -m unittest`.

## Worked examples
| basket                                   | coupon | region | subtotal | discount | tax  | total |
|------------------------------------------|--------|--------|----------|----------|------|-------|
| 3 x 1999                                 | -      | US     | 5997     | 0        | 0    | 5997  |
| 12 x 1250                                | SAVE10 | DE     | 15000    | 2175     | 2437 | 15262 |
| 40 x 333 and 10 x 105                    | VIP20  | JP     | 14370    | 4024     | 1035 | 11381 |
