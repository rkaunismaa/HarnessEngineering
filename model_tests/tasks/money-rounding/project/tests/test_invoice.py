from billing.invoice import invoice_total, line_total


def test_simple_line():
    assert line_total(2, "1.10") == "2.20"


def test_invoice_total():
    assert invoice_total([(1, "2.675"), (2, "1.10")]) == "4.88"
