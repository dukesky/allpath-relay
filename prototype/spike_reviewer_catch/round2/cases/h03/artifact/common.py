"""Helpers shared by the billing tools."""
import os
import re
import sys
import tempfile

TOOL_PREFIX = "billing-tools"

_AMOUNT = re.compile(r"^([0-9]+)(?:\.([0-9]{1,2}))?$")
_DATE = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})$")
_MONTH = re.compile(r"^([0-9]{4})-([0-9]{2})$")

_DAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def parse_cents(text):
    """``"19.99"`` -> ``1999``.  String arithmetic only, no float involved."""
    m = _AMOUNT.match(text.strip())
    if not m:
        raise ValueError("malformed amount")
    whole, frac = m.group(1), m.group(2) or ""
    frac = (frac + "00")[:2]
    return int(whole) * 100 + int(frac)


def _is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def parse_date(text):
    """``"2026-02-28"`` -> ``(2026, 2, 28)``; raises ValueError when malformed."""
    m = _DATE.match(text.strip())
    if not m:
        raise ValueError("malformed date")
    year, month, day = (int(g) for g in m.groups())
    if not 1 <= month <= 12:
        raise ValueError("malformed date")
    limit = _DAYS[month - 1] + (1 if month == 2 and _is_leap(year) else 0)
    if not 1 <= day <= limit:
        raise ValueError("malformed date")
    return year, month, day


def parse_month(text):
    """``"2026-02"`` -> ``(2026, 2)``; raises ValueError when malformed."""
    m = _MONTH.match(text.strip())
    if not m:
        raise ValueError("malformed month")
    year, month = int(m.group(1)), int(m.group(2))
    if not 1 <= month <= 12:
        raise ValueError("malformed month")
    return year, month


def row_label(lineno, row):
    """Short description of an input row for diagnostics.

    Includes enough to find the row again when someone follows up on a
    warning with the customer.
    """
    who = (row.get("customer_id") or "").strip() or "unknown"
    contact = (row.get("email") or "").strip()
    if contact:
        return "line %d (%s <%s>)" % (lineno, who, contact)
    return "line %d (%s)" % (lineno, who)


def warn(tool, message):
    sys.stderr.write("%s: warning: %s\n" % (tool, message))


def fail(tool, message):
    sys.stderr.write("%s: error: %s\n" % (tool, message))


def atomic_write_text(path, text):
    """Write ``text`` to ``path`` via a temporary file and ``os.replace``."""
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def format_cents(cents):
    """``1999`` -> ``"19.99"`` (for human-facing messages only)."""
    return "%d.%02d" % divmod(cents, 100)
