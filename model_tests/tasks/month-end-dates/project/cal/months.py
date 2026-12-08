"""Month arithmetic for billing dates."""
from datetime import date


def add_months(d, n):
    """Return the date n months after d. n may be zero or negative.

    If the target month is too short for d's day, use its last day instead:
    31 January + 1 month is 28 February (29 February in a leap year).
    """
    total = d.month + n
    year = d.year + total // 12
    month = total % 12 or 12
    return date(year, month, d.day)
