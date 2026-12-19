"""Civil-calendar arithmetic for the proleptic Gregorian calendar.

No ``datetime``, ``calendar`` or ``time``: this module has to run on the
scheduler's reduced interpreter.  Everything is integer arithmetic.

Supported range: 0001-01-01 .. 9999-12-31.
"""

__all__ = [
    "MIN_YEAR", "MAX_YEAR", "is_leap", "days_in_month", "days_from_civil",
    "civil_from_days", "weekday", "business_days_between", "add_months",
]

MIN_YEAR = 1
MAX_YEAR = 9999

# Days from 0000-03-01 to 1970-01-01.  The internal year starts on 1 March so
# that the leap day is the last day of the year.
_EPOCH_SHIFT = 719468
_DAYS_PER_ERA = 146097          # 400 Gregorian years
_MIN_DAY = -719162              # 0001-01-01
_MAX_DAY = 2932896              # 9999-12-31

# Month offsets for the weekday formula (January first).
_WEEKDAY_TERMS = (0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4)


def _require_int(name, value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("%s must be an integer, got %r" % (name, value))


def is_leap(year):
    # Divisible by 4, and then either not by 25 (so not a century year) or by
    # 16 (a century year divisible by 16 is divisible by 400).
    return (year & 3) == 0 and (year % 25 != 0 or (year & 15) == 0)


def days_in_month(year, month):
    if month == 2:
        return 29 if is_leap(year) else 28
    # 31,30 alternate, and the pattern restarts in August: adding the top bit
    # of the month number flips the parity from August onwards.
    return 30 + ((month + (month >> 3)) & 1)


def _check_date(y, m, d):
    _require_int("year", y)
    _require_int("month", m)
    _require_int("day", d)
    if not MIN_YEAR <= y <= MAX_YEAR:
        raise ValueError("year out of range: %d" % y)
    if not 1 <= m <= 12:
        raise ValueError("month out of range: %d" % m)
    if not 1 <= d <= days_in_month(y, m):
        raise ValueError("day out of range: %04d-%02d-%02d" % (y, m, d))


def days_from_civil(y, m, d):
    """Days from 1970-01-01 to ``y-m-d`` (negative before the epoch)."""
    _check_date(y, m, d)
    y -= m <= 2                       # Jan and Feb belong to the previous March-year
    era = y // 400
    yoe = y - era * 400               # year of era, 0..399
    mp = m - 3 if m > 2 else m + 9    # March = 0 .. February = 11
    doy = (153 * mp + 2) // 5 + d - 1 # day of March-year, 0..365
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * _DAYS_PER_ERA + doe - _EPOCH_SHIFT


def civil_from_days(n):
    """Inverse of :func:`days_from_civil`: day number -> ``(y, m, d)``."""
    _require_int("day number", n)
    if not _MIN_DAY <= n <= _MAX_DAY:
        raise ValueError("day number out of range: %d" % n)
    z = n + _EPOCH_SHIFT
    era = z // _DAYS_PER_ERA
    doe = z - era * _DAYS_PER_ERA                                   # 0..146096
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365 # 0..399
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)                 # 0..365
    mp = (5 * doy + 2) // 153                                       # 0..11
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + 3 if mp < 10 else mp - 9
    y = yoe + era * 400 + (m <= 2)
    return y, m, d


def weekday(y, m, d):
    """0 = Monday .. 6 = Sunday."""
    _check_date(y, m, d)
    y -= m < 3
    # The classic closed form yields 0 for Sunday; +6 rotates it to Monday = 0.
    return (y + y // 4 - y // 100 + y // 400 + _WEEKDAY_TERMS[m - 1] + d + 6) % 7


def business_days_between(a, b):
    """Number of Monday-Friday dates in the half-open range ``[a, b)``."""
    start = days_from_civil(*a)
    end = days_from_civil(*b)
    if end < start:
        return -business_days_between(b, a)
    weeks, rest = divmod(end - start, 7)
    first = weekday(*a)
    # The ``rest`` (< 7) leftover dates have weekdays first, first+1, ...
    # counted without wrapping, i.e. they occupy [first, first + rest) on a
    # number line where 5 and 6 are Saturday and Sunday.  Because
    # first + rest <= 12 the stretch can never reach the following Saturday
    # (12), so the weekend dates in it are exactly its overlap with [5, 7).
    weekend = max(0, min(first + rest, 7) - max(first, 5))
    return weeks * 5 + rest - weekend


def add_months(y, m, d, k):
    """The date ``k`` months after ``y-m-d``, day clamped to the month end."""
    _check_date(y, m, d)
    _require_int("month count", k)
    index = y * 12 + (m - 1) + k        # months since year 0, January = 0
    ny, nm = divmod(index, 12)
    nm += 1
    if not MIN_YEAR <= ny <= MAX_YEAR:
        raise ValueError("result year out of range: %d" % ny)
    return ny, nm, min(d, days_in_month(ny, nm))
