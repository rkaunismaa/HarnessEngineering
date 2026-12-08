from decimal import Decimal

from books.parse import parse_amount


def test_plain():
    assert parse_amount("12.50") == Decimal("12.50")


def test_currency_and_separators():
    assert parse_amount("$1,234.50") == Decimal("1234.50")


def test_minus_sign():
    assert parse_amount("-3.00") == Decimal("-3.00")
