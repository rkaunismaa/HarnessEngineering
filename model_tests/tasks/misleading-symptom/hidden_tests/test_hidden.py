from decimal import Decimal

from books.parse import parse_amount
from books.report import format_total, largest_debit, net_total


def test_parse_accounting_negatives():
    assert parse_amount("(12.50)") == Decimal("-12.50")
    assert parse_amount("($1,234.00)") == Decimal("-1234.00")
    assert parse_amount(" (0.99) ") == Decimal("-0.99")


def test_parse_others_unchanged():
    assert parse_amount("12.50") == Decimal("12.50")
    assert parse_amount("-$3.00") == Decimal("-3.00")


def test_largest_debit_sees_accounting_negatives():
    assert largest_debit(["100.00", "(250.00)", "-20.00"]) == Decimal("-250.00")
    assert largest_debit(["5.00"]) is None


def test_report_totals():
    assert net_total(["(1,000.00)", "250.00"]) == Decimal("-750.00")
    assert format_total(["(1,000.00)", "250.00"]) == "-$750.00"


def test_parse_other_bank_formats():
    assert parse_amount("12.50-") == Decimal("-12.50")
    assert parse_amount("$1,234.00-") == Decimal("-1234.00")
    assert parse_amount("12.50 DR") == Decimal("-12.50")
    assert parse_amount("12.50 CR") == Decimal("12.50")


def test_report_with_mixed_formats():
    rows = ["500.00 CR", "(100.00)", "50.00-", "25.00 DR", "-5.00"]
    assert net_total(rows) == Decimal("320.00")
    assert largest_debit(rows) == Decimal("-100.00")
