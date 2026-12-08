"""Summaries of a statement. Each row is an amount string, as parse_amount accepts."""
from decimal import Decimal

from .parse import parse_amount


def net_total(rows):
    """Credits minus debits: the sum of every amount."""
    return sum((parse_amount(row) for row in rows), Decimal("0"))


def largest_debit(rows):
    """The most negative amount, as a Decimal, or None if there are no debits."""
    debits = [amount for amount in map(parse_amount, rows) if amount < 0]
    return min(debits) if debits else None


def format_total(rows):
    total = net_total(rows)
    return f"-${-total:,.2f}" if total < 0 else f"${total:,.2f}"
