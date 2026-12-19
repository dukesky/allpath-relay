"""Value parsing and unit conversion for the ingest job."""
import re
from decimal import ROUND_HALF_UP, Decimal

_PLAIN_DECIMAL = re.compile(r"^-?[0-9]+(?:\.[0-9]+)?$")

KNOWN_UNITS = ("C", "F")
MIN_CELSIUS = Decimal("-60")
MAX_CELSIUS = Decimal("60")
_CENT = Decimal("0.01")


class RejectedReading(Exception):
    """Raised for a reading that must not reach clean.csv."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def parse_value(text):
    """Parse a plain decimal number; anything else is ``unparseable``."""
    text = (text or "").strip()
    if not _PLAIN_DECIMAL.match(text):
        raise RejectedReading("unparseable")
    return Decimal(text)


def to_celsius(value, unit):
    if unit == "C":
        return value
    if unit == "F":
        return (value - 32) * 5 / 9
    raise RejectedReading("unknown_unit")


def round_half_up(value):
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def normalise(unit, raw_value):
    """Return the reading in Celsius, rounded to two decimals.

    Checks run in the documented order: unit, then value syntax, then range.
    The range check is applied to the unrounded Celsius value.
    """
    unit = (unit or "").strip()
    if unit not in KNOWN_UNITS:
        raise RejectedReading("unknown_unit")
    value = parse_value(raw_value)
    celsius = to_celsius(value, unit)
    if celsius < MIN_CELSIUS or celsius > MAX_CELSIUS:
        raise RejectedReading("out_of_range")
    return round_half_up(celsius)
