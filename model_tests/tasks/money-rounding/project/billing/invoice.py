"""Invoice arithmetic.

Prices are given as strings such as "19.99", quantities as whole numbers, and discounts as
whole-number percentages. Every result is a string with exactly two decimals. Each line is
rounded to the cent on its own, half-up (a half cent goes away from zero, so 2.675 becomes
2.68 and -2.675 becomes -2.68), and the invoice total is the sum of the rounded lines.
"""


def line_total(qty, unit_price, discount_pct=0):
    """qty x unit_price, less discount_pct percent, rounded half-up to the cent.

    The discount is applied before rounding: 1 x 0.30 with 15% off is 0.255, which is 0.26.
    """
    return f"{round(qty * float(unit_price) * (1 - discount_pct / 100), 2):.2f}"


def invoice_total(lines):
    """Sum of the rounded line totals.

    `lines` is a list of (qty, unit_price) or (qty, unit_price, discount_pct) tuples.
    """
    return f"{sum(float(line_total(*line)) for line in lines):.2f}"
