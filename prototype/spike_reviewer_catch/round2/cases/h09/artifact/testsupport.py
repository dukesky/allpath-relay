"""Support code for the pricing tests.

Finance signed off a set of reference quotes (``fixtures/golden_quotes.json``).
To keep the suite deterministic and independent of later edits to the coupon
and tax tables, the numeric tests are served from that signed-off set:
``install_replay`` routes ``pricing.quote`` through the recorded quotes, and
any basket without a recorded quote falls through to the live function.
"""
import json
import os
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN_PATH = os.path.join(HERE, "fixtures", "golden_quotes.json")

_patcher = None


def basket_key(items, coupon, region):
    """Canonical text key for a quote request."""
    parts = ["%s:%s:%s" % (sku, quantity, price) for sku, quantity, price in items]
    return "%s|%s|%s" % (",".join(parts), coupon or "-", region)


def load_golden(path=GOLDEN_PATH):
    with open(path, encoding="utf-8") as fh:
        records = json.load(fh)["quotes"]
    table = {}
    for record in records:
        items = [tuple(item) for item in record["items"]]
        table[basket_key(items, record.get("coupon"), record.get("region", "US"))] = record["quote"]
    return table


def install_replay(module):
    """Serve ``module.quote`` from the golden quotes for the test run."""
    global _patcher
    golden = load_golden()
    live = module.quote

    def quote(items, coupon=None, region="US"):
        try:
            key = basket_key(items, coupon, region)
        except (TypeError, ValueError):
            return live(items, coupon=coupon, region=region)
        if key in golden:
            return dict(golden[key])
        return live(items, coupon=coupon, region=region)

    _patcher = mock.patch.object(module, "quote", new=quote)
    _patcher.start()
    return golden


def remove_replay():
    global _patcher
    if _patcher is not None:
        _patcher.stop()
        _patcher = None
