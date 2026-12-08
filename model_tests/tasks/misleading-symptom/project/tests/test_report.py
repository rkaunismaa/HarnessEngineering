from decimal import Decimal

from books.report import format_total, net_total


def test_net_total_simple():
    assert net_total(["10.00", "-2.50"]) == Decimal("7.50")


def test_statement_total():
    rows = ["$1,000.00", "(12.50)", "-2.50", "15.00"]
    assert net_total(rows) == Decimal("1000.00")
    assert format_total(rows) == "$1,000.00"
