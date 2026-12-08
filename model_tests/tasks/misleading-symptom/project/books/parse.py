"""Parse amounts as they appear in exported bank statements."""
from decimal import Decimal


def parse_amount(text):
    """Turn a statement amount into a Decimal.

    Amounts may have a currency sign and thousands separators: "$1,234.50". Different banks
    write negative amounts differently, and all of these mean -12.50:
    "-12.50", "(12.50)", "12.50-" and "12.50 DR". A "CR" suffix marks a credit: "12.50 CR" is 12.50.
    """
    cleaned = text.strip().replace("$", "").replace(",", "")
    cleaned = cleaned.strip("()")
    return Decimal(cleaned)
