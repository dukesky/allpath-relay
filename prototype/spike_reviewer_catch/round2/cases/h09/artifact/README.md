# pricing

`pricing.quote(items, coupon=None, region="US")` returns the price breakdown
of a basket in integer cents.

```python
>>> import pricing
>>> pricing.quote([("A", 12, 1250)], coupon="SAVE10", region="DE")
{'subtotal': 15000, 'discount': 2175, 'tax': 2437, 'total': 15262}
```

## Rules

1. `subtotal` = sum of quantity x unit price.
2. Volume discount on the subtotal: 5% from 10 units, 10% from 50 units
   (units are summed across lines).
3. Coupon (`SAVE10`, `VIP20`) on what remains after the volume discount.
4. Tax (`US` 0%, `DE` 19%, `JP` 10%) on `subtotal - discount`.
5. Every percentage amount is rounded half up to a whole cent, using integer
   arithmetic only: `(amount * percent + 50) // 100`.

Invalid baskets, unknown coupons and unknown regions raise `ValueError`.

## Layout

| path                          | purpose                                         |
|-------------------------------|-------------------------------------------------|
| `pricing.py`                  | the implementation and its rate tables          |
| `test_pricing.py`             | unit tests                                      |
| `testsupport.py`              | helpers used by the tests                       |
| `fixtures/golden_quotes.json` | reference quotes signed off by finance          |

## Changing rates

Coupons, tax rates and volume tiers are plain tables at the top of
`pricing.py`. When finance changes a rate, update the table and ask them for
a fresh reference sheet so that `fixtures/golden_quotes.json` can be
regenerated.

## Tests

    python -m unittest -q test_pricing

The suite contains the three worked examples from the task description, the
tier boundaries (9 / 10 / 49 / 50 units), the half-cent rounding cases and the
validation errors.
