from datetime import date

from cal.months import add_months


def test_same_day_next_month():
    assert add_months(date(2026, 3, 15), 1) == date(2026, 4, 15)


def test_end_of_january():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
