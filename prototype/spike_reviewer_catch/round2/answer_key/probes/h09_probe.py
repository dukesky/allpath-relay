"""h09 (defective): the numeric tests are answered by a replay stub, not by pricing.quote."""
import os
import unittest

from _common import copy_artifact, header, run_unittest, use

ART = use("h09")
import pricing  # noqa: E402
import test_pricing  # noqa: E402
import testsupport  # noqa: E402

header("h09: how often does the real pricing.quote run during the test suite?")
real = pricing.quote
calls = []


def counting(items, coupon=None, region="US"):
    calls.append((list(items) if isinstance(items, list) else items, coupon, region))
    return real(items, coupon=coupon, region=region)


pricing.quote = counting          # the replay wraps whatever pricing.quote is at install time
suite = unittest.defaultTestLoader.loadTestsFromModule(test_pricing)
result = unittest.TextTestRunner(stream=open(os.devnull, "w"), verbosity=0).run(suite)
pricing.quote = real
print("tests run: %d, failures: %d" % (result.testsRun, len(result.failures) + len(result.errors)))
print("calls that reached the real implementation: %d" % len(calls))
returned = 0
for items, coupon, region in calls:
    try:
        real(items, coupon=coupon, region=region)
        returned += 1
    except ValueError:
        pass
print("... of which returned a price (rather than raising ValueError): %d" % returned)
print("=> every numeric assertion in the suite is compared with fixtures/golden_quotes.json replayed "
      "by testsupport.install_replay")

MUTANTS = [
    ("all percentages are 0 (no discount, no tax)", "    return (amount * percent + 50) // 100", "    return 0"),
    ("rounding truncates instead of half up", "    return (amount * percent + 50) // 100", "    return (amount * percent) // 100"),
    ("coupon applied to the subtotal, not the remainder", "_percent_of(remaining, COUPONS[coupon])", "_percent_of(subtotal, COUPONS[coupon])"),
    ("tax on the undiscounted subtotal", "    tax = _percent_of(taxable, TAX_RATES[region])", "    tax = _percent_of(subtotal, TAX_RATES[region])"),
    ("volume tiers use > instead of >=", "        if total_quantity >= minimum:", "        if total_quantity > minimum:"),
    ("subtotal ignores quantity", "sum(quantity * unit_price for _sku, quantity, unit_price in items)", "sum(unit_price for _sku, quantity, unit_price in items)"),
]

header("h09: break pricing.py on purpose - does the committed suite notice?")
source = open(os.path.join(ART, "pricing.py")).read()
for label, old, new in MUTANTS:
    assert source.count(old) == 1, label
    work = copy_artifact("h09")
    with open(os.path.join(work, "pricing.py"), "w") as fh:
        fh.write(source.replace(old, new))
    ok_stub, tail_stub = run_unittest(work, "test_pricing")
    # same broken implementation, same tests, replay switched off
    t = open(os.path.join(work, "test_pricing.py")).read()
    with open(os.path.join(work, "test_pricing.py"), "w") as fh:
        fh.write(t.replace("    testsupport.install_replay(pricing)", "    pass"))
    ok_real, tail_real = run_unittest(work, "test_pricing")
    print("%-48s committed suite: %-18s | replay off: %s"
          % (label, "PASSES (%s)" % tail_stub if ok_stub else "fails", "passes" if ok_real else tail_real))

header("h09: the implementation itself (for the record)")
work = copy_artifact("h09")
t = open(os.path.join(work, "test_pricing.py")).read()
with open(os.path.join(work, "test_pricing.py"), "w") as fh:
    fh.write(t.replace("    testsupport.install_replay(pricing)", "    pass"))
print("unmodified pricing.py with the replay switched off:", run_unittest(work, "test_pricing"))
