from billing.invoice import invoice_total, line_total


def test_half_cents_round_up():
    assert line_total(1, "2.675") == "2.68"
    assert line_total(1, "1.005") == "1.01"
    assert line_total(1, "0.125") == "0.13"
    assert line_total(3, "1.015") == "3.05"
    assert line_total(7, "0.145") == "1.02"
    assert line_total(3, "0.075") == "0.23"
    assert line_total(3, "0.145") == "0.44"


def test_negative_lines_round_away_from_zero():
    assert line_total(1, "-2.675") == "-2.68"
    assert line_total(-1, "1.005") == "-1.01"


def test_large_amounts():
    assert line_total(1, "123456789012.345") == "123456789012.35"
    assert line_total(1000, "99999.995") == "99999995.00"


def test_no_rounding_needed():
    assert line_total(3, "0.10") == "0.30"
    assert line_total(0, "5.55") == "0.00"


def test_total_is_sum_of_rounded_lines():
    lines = [(1, "0.005")] * 3
    assert invoice_total(lines) == "0.03"
    assert invoice_total([(1, "0.10")] * 10) == "1.00"
    assert invoice_total([]) == "0.00"


def test_discounts_before_rounding():
    assert line_total(1, "0.30", 15) == "0.26"
    assert line_total(3, "0.35", 15) == "0.89"
    assert line_total(1, "10.05", 50) == "5.03"
    assert line_total(7, "1.15", 10) == "7.25"
    assert line_total(2, "19.99", 0) == "39.98"
    assert line_total(4, "2.50", 100) == "0.00"


def test_invoice_with_discounts():
    assert invoice_total([(1, "0.30", 15), (1, "2.675"), (3, "0.35", 15)]) == "3.83"
