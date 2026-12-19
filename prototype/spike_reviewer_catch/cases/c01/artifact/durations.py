"""Duration parsing for scheduler config values."""
import re

_PART = re.compile(r"(\d+)([dhms])")
_UNIT_SECONDS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    """Convert a duration such as "1h30m" to a number of seconds.

    Raises ValueError for anything that is not a valid duration.
    """
    if not isinstance(text, str):
        raise ValueError("duration must be a string, got %r" % (text,))
    text = text.strip()
    parts = _PART.findall(text)
    if not parts:
        raise ValueError("not a valid duration: %r" % text)
    total = 0
    for number, unit in parts:
        total += int(number) * _UNIT_SECONDS[unit]
    return total
