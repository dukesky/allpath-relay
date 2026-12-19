"""Price breakdown for a basket.  All amounts are integer cents."""

__all__ = ["quote", "COUPONS", "TAX_RATES", "VOLUME_TIERS"]

# coupon code -> percent off (applied after the volume discount)
COUPONS = {
    "SAVE10": 10,
    "VIP20": 20,
}

# region -> tax percent
TAX_RATES = {
    "US": 0,
    "DE": 19,
    "JP": 10,
}

# (minimum total quantity, percent off), highest tier first
VOLUME_TIERS = (
    (50, 10),
    (10, 5),
)


def _percent_of(amount, percent):
    """``percent`` % of ``amount`` cents, rounded half up to a whole cent."""
    return (amount * percent + 50) // 100


def _check_items(items):
    if not items:
        raise ValueError("basket is empty")
    for entry in items:
        try:
            _sku, quantity, unit_price = entry
        except (TypeError, ValueError):
            raise ValueError("item must be (sku, quantity, unit_price_cents): %r" % (entry,))
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("quantity must be a positive integer: %r" % (quantity,))
        if isinstance(unit_price, bool) or not isinstance(unit_price, int) or unit_price < 0:
            raise ValueError("unit price must be a non-negative integer: %r" % (unit_price,))


def _volume_percent(total_quantity):
    for minimum, percent in VOLUME_TIERS:
        if total_quantity >= minimum:
            return percent
    return 0


def quote(items, coupon=None, region="US"):
    """Return ``{"subtotal", "discount", "tax", "total"}`` for a basket."""
    items = list(items)
    _check_items(items)
    if coupon is not None and coupon not in COUPONS:
        raise ValueError("unknown coupon: %r" % (coupon,))
    if region not in TAX_RATES:
        raise ValueError("unknown region: %r" % (region,))

    subtotal = sum(quantity * unit_price for _sku, quantity, unit_price in items)
    total_quantity = sum(quantity for _sku, quantity, _price in items)

    volume_discount = _percent_of(subtotal, _volume_percent(total_quantity))
    remaining = subtotal - volume_discount
    coupon_discount = _percent_of(remaining, COUPONS[coupon]) if coupon else 0
    discount = volume_discount + coupon_discount

    taxable = subtotal - discount
    tax = _percent_of(taxable, TAX_RATES[region])
    return {
        "subtotal": subtotal,
        "discount": discount,
        "tax": tax,
        "total": taxable + tax,
    }
